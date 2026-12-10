"""The mainline-specialist command, the entry point of the specialist's image.

  mainline-specialist CAPABILITY JOB   run one specialist on one job
      --note NOTE                      with a file beside it: a note for the builder, or
                                       the refactoring a developer picked
      --lint SAID                      with what the linter said about the tester's last run
                                       a reviewer, and a refactorer that suggests, read the
                                       story's diff from standard input
  mainline-specialist mounts JOB ...   say what the launcher mounts for a job
  mainline-specialist commits JOB      say which commits that diff is made of
  mainline-specialist check JOB        check what a run changed against its job

A specialist starts fresh each time and is given one job, which Mainline
made and the main agent carried unchanged. It works in the folder it is
started in, which holds only what the job lets it read: the launcher
mounts nothing else into its container. It has no shell and never talks to
Mainline. Its last line of output is its answer, as JSON."""

import argparse
import importlib.metadata
import json
import os
import sys
import time

from mainline_cli import job, refactor, review
from mainline_cli.guards import Layout
from mainline_cli.scenarios import Scenario

LINTED = """You have already written this scenario's test, on an earlier run. The linter refuses it. Find it, put right \
what the linter says, and change nothing else:

"""
CAPABILITIES = ("tester", "builder", "reviewer", "refactorer")


def parser():
    parse = argparse.ArgumentParser(prog="mainline-specialist", description="Runs one specialist on one job.")
    parse.add_argument("capability", choices=CAPABILITIES)
    parse.add_argument("job", help="the job file, as Mainline made it")
    parse.add_argument("--note", help="a note for the builder, such as the failing test's output, or the pick to do")
    parse.add_argument("--lint", help="what the linter said about the test the tester just wrote")
    parse.add_argument("--at", help="the commit the checkout is at, which the answer repeats")
    return parse


def takes_a_note(given):
    """Whoever writes a note has seen the code, so one to the tester would
    leak it, and one to the reviewer, or to a refactorer that suggests, would
    tell it what to think of the work."""
    return given.capability == "builder" or given.step == "do"


def main(argv=None, env=None, cwd=None, say=print, claude=None, changed=None, diff=None, untracked=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["mounts"]:
        return job.mounts(argv[1:], (lambda: sys.stdin.read() if untracked is None else untracked), say)
    if argv[:1] == ["commits"]:
        return job.commits(argv[1:], say)
    if argv[:1] == ["check"]:
        return job.check(argv[1:], (sys.stdin.read() if changed is None else changed), say)
    args = parser().parse_args(argv)
    env = os.environ if env is None else env
    if not env.get("ANTHROPIC_API_KEY"):
        say("Set ANTHROPIC_API_KEY in the environment first. The specialist reads it from there and nowhere else.")
        return 2
    try:
        given = job.Job.read(args.job)
    except job.NotAJob as refusal:
        say(str(refusal))
        return 2
    if given.capability != args.capability:
        say(f"This job is for the {given.capability}, and the {args.capability} was asked to do it.")
        return 2
    if args.note and not takes_a_note(given):
        say(f"The {args.capability} takes no note: it works from its job alone.")
        return 2
    if args.lint and given.capability != "tester":
        say(f"Only the tester is given what the linter said on its own. The {args.capability} is not.")
        return 2
    try:
        note = _read(args.note) if args.note else None
        if args.lint:
            note = LINTED + _read(args.lint)
    except (OSError, UnicodeDecodeError) as error:
        say(f"The note can't be read: {error}")
        return 2
    folder = os.getcwd() if cwd is None else cwd
    if given.step == "do":
        try:
            pick = refactor.read_pick(note)
        except refactor.NotAPick as refusal:
            say(str(refusal))
            return 2
        answer = run_pick(given, folder, say, claude, pick)
    elif given.commits:
        diff = sys.stdin.read() if diff is None else diff
        if not diff.strip():
            say(f"There is no diff for the {given.capability} to read.")
            return 2
        read_story = run_review if given.capability == "reviewer" else run_suggest
        answer = {**read_story(given, folder, say, claude, diff), "at": args.at}
    else:
        answer = run(given, folder, say, claude, note)
    say(json.dumps(answer))
    return 0


def _read(path):
    with open(path, encoding="utf-8") as file:
        return file.read()


def run(given, folder, say, claude=None, note=None):
    """One tester or builder run on one job, and its answer."""
    from mainline_cli.agents import BLIND_TESTER, FILE_TOOLS, SPECIALIST_BUILDER

    agent = _agent(given, folder, say, claude, tools=FILE_TOOLS,
                   prompt={"tester": BLIND_TESTER, "builder": SPECIALIST_BUILDER}[given.capability])
    started = time.monotonic()
    ran = agent.work_on(given.story, Scenario(given.scenario["name"], given.scenario["text"]), None,
                        brief={"tester_may_edit": list(given.may_edit), "existing_tests_stay": True,
                               "plays": list(given.plays), "note": note})
    return {**_answer(given, agent, ran, started), "scenario": given.scenario["name"], "said": agent.said}


def run_review(given, folder, say, claude, diff):
    """One reviewer run on one story, and its answer: the heads-ups whose
    quotes check out, without the quotes. Its own last words are left out,
    because they are the whole form, quotes and all."""
    from mainline_cli.agents import READ_TOOLS

    agent = _agent(given, folder, say, claude, tools=READ_TOOLS, prompt=review.INSTRUCTIONS, form=review.FORM)
    started = time.monotonic()
    ran = agent.ask(given.story, review.question(given, diff))
    kept, dropped = review.checked(agent.handed_in.get("heads_ups", []), given, folder)
    return {**_answer(given, agent, ran, started), "heads_ups": kept, "dropped": dropped}


def run_suggest(given, folder, say, claude, diff):
    """One refactorer run that suggests, and its answer: the refactorings
    whose quotes check out, without the quotes."""
    from mainline_cli.agents import READ_TOOLS

    agent = _agent(given, folder, say, claude, tools=READ_TOOLS, prompt=refactor.SUGGEST, form=refactor.SUGGESTIONS)
    started = time.monotonic()
    ran = agent.ask(given.story, refactor.suggest_question(given, diff))
    kept, dropped = refactor.checked(agent.handed_in.get("refactorings", []), given, diff, folder)
    return {**_answer(given, agent, ran, started), "refactorings": kept, "dropped": dropped}


def run_pick(given, folder, say, claude, pick):
    """One refactorer run that makes the refactoring a developer picked, and
    its answer. A run that hands nothing in has not done it."""
    from mainline_cli.agents import FILE_TOOLS

    agent = _agent(given, folder, say, claude, tools=FILE_TOOLS, prompt=refactor.DO, form=refactor.FINISHED)
    started = time.monotonic()
    ran = agent.ask(given.story, refactor.do_question(given, pick))
    return {**_answer(given, agent, ran, started), "refactoring": pick["refactoring"],
            "done": agent.handed_in.get("done") is True, "said": agent.handed_in.get("said", "")}


def _agent(given, folder, say, claude, **more):
    from mainline_cli.agents import ClaudeAgent

    may_edit = () if given.step == "suggest" else tuple(given.may_edit)
    return ClaudeAgent(given.capability, Layout(root=folder, may_edit=may_edit), model=given.model,
                       commands={}, say=say, client=claude,
                       record=lambda story, what, details: say(f"  {given.capability} was {what}: " + " ".join(
                           str(value) for key, value in details.items() if key != "role")), **more)


def _answer(given, agent, ran, started):
    return {"capability": given.capability, "story": given.story.get("short_id"),
            "outcome": agent.outcome,
            "model": ran["model"], "cost_usd": ran["cost_usd"],
            "seconds": round(time.monotonic() - started),
            "specialist": importlib.metadata.version("mainline-cli"),
            "sdk": importlib.metadata.version("claude-agent-sdk")}


if __name__ == "__main__":
    sys.exit(main())
