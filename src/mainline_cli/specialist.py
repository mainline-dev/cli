"""The mainline-specialist command, the entry point of the specialist's image.

  mainline-specialist CAPABILITY JOB   run one specialist on one job
      --note NOTE                      with a note beside it, for the builder only
  mainline-specialist mounts JOB ...   say what the launcher mounts for a job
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

from mainline_cli import job
from mainline_cli.guards import Layout
from mainline_cli.scenarios import Scenario

CAPABILITIES = ("tester", "builder")
# Whoever writes a note has seen the code, so one to the tester would leak it.
TAKES_A_NOTE = ("builder",)


def parser():
    parse = argparse.ArgumentParser(prog="mainline-specialist", description="Runs one specialist on one job.")
    parse.add_argument("capability", choices=CAPABILITIES)
    parse.add_argument("job", help="the job file, as Mainline made it")
    parse.add_argument("--note", help="a file with a note for the builder, such as the failing test's output")
    return parse


def main(argv=None, env=None, cwd=None, say=print, claude=None, changed=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["mounts"]:
        return job.mounts(argv[1:], say)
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
    say(json.dumps(run(given, os.getcwd() if cwd is None else cwd, say, claude, note)))
    return 0


def _read(path):
    with open(path, encoding="utf-8") as file:
        return file.read()


def run(given, folder, say, claude=None, note=None):
    """One specialist run on one job, and its answer."""
    from mainline_cli.agents import BLIND_TESTER, SPECIALIST_BUILDER, ClaudeAgent

    layout = Layout(root=folder, may_edit=tuple(given.may_edit))
    agent = ClaudeAgent(given.capability, layout, model=given.model, commands={},
                        record=lambda story, what, details: say(f"  {given.capability} was {what}: " + " ".join(
                            str(value) for key, value in details.items() if key != "role")),
                        say=say, client=claude, own_tools=True,
                        prompt={"tester": BLIND_TESTER, "builder": SPECIALIST_BUILDER}[given.capability])
    started = time.monotonic()
    ran = agent.work_on(given.story, Scenario(given.scenario["name"], given.scenario["text"]), None,
                        brief={"tester_may_edit": list(given.may_edit), "existing_tests_stay": True,
                               "plays": list(given.plays), "note": note})
    return {"capability": given.capability, "story": given.story.get("short_id"),
            "scenario": given.scenario["name"], "outcome": agent.outcome, "said": agent.said,
            "model": ran["model"], "cost_usd": ran["cost_usd"],
            "seconds": round(time.monotonic() - started),
            "specialist": importlib.metadata.version("mainline-cli"),
            "sdk": importlib.metadata.version("claude-agent-sdk")}


if __name__ == "__main__":
    sys.exit(main())
