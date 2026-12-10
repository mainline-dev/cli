"""The mainline-specialist command, the entry point of the specialist's image.

  mainline-specialist CAPABILITY JOB   run one specialist on one job
      --note NOTE                      with a note beside it, for the builder only
                                       the reviewer reads the story's diff from standard input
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

from mainline_cli import job, review
from mainline_cli.guards import Layout
from mainline_cli.scenarios import Scenario

CAPABILITIES = ("tester", "builder", "reviewer")
# Whoever writes a note has seen the code, so one to the tester would leak it.
# One to the reviewer would tell it what to think of the work.
TAKES_A_NOTE = ("builder",)


def parser():
    parse = argparse.ArgumentParser(prog="mainline-specialist", description="Runs one specialist on one job.")
    parse.add_argument("capability", choices=CAPABILITIES)
    parse.add_argument("job", help="the job file, as Mainline made it")
    parse.add_argument("--note", help="a file with a note for the builder, such as the failing test's output")
    parse.add_argument("--at", help="the commit the checkout is at, which a reviewer's answer repeats")
    return parse


def main(argv=None, env=None, cwd=None, say=print, claude=None, changed=None, diff=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["mounts"]:
        return job.mounts(argv[1:], say)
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
    if args.note and args.capability not in TAKES_A_NOTE:
        say(f"The {args.capability} takes no note: it works from its job alone.")
        return 2
    try:
        note = _read(args.note) if args.note else None
    except (OSError, UnicodeDecodeError) as error:
        say(f"The note can't be read: {error}")
        return 2
    folder = os.getcwd() if cwd is None else cwd
    if args.capability != "reviewer":
        say(json.dumps(run(given, folder, say, claude, note)))
        return 0
    diff = sys.stdin.read() if diff is None else diff
    if not diff.strip():
        say("There is no diff to review.")
        return 2
    say(json.dumps({**run_review(given, folder, say, claude, diff), "at": args.at}))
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


def _agent(given, folder, say, claude, **more):
    from mainline_cli.agents import ClaudeAgent

    return ClaudeAgent(given.capability, Layout(root=folder, may_edit=tuple(given.may_edit)), model=given.model,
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
