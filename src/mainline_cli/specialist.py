"""The mainline-specialist command.

  mainline-specialist CAPABILITY STORY_ID SCENARIO   run one specialist on one scenario of a story

A specialist starts fresh each time, takes its story from Mainline by its
ID, and works on the one scenario it is given by name. The tester works in a
folder of its own, outside the repository and without git, which holds the
story's scenarios and the paths the repository lets a tester read. The
application's code isn't there to read."""

import argparse
import dataclasses
import os
import sys

from mainline_cli import job
from mainline_cli.cli import DEFAULT_MODEL, DEFAULT_SERVER
from mainline_cli.repo import GitRepo
from mainline_cli.scenarios import scenarios_in

CAPABILITIES = ["tester"]


def parser():
    parse = argparse.ArgumentParser(prog="mainline-specialist",
                                    description="Runs one specialist on one scenario of a story.")
    parse.add_argument("--server", default=DEFAULT_SERVER, help=f"Mainline's MCP address (default {DEFAULT_SERVER})")
    parse.add_argument("--model", default=DEFAULT_MODEL, help=f"Claude model (default {DEFAULT_MODEL})")
    parse.add_argument("capability", choices=CAPABILITIES)
    parse.add_argument("story_id")
    parse.add_argument("scenario", help="the scenario's name, as Mainline has it")
    return parse


def main(argv=None, env=None, cwd=None, say=print, sign_in=None, claude=None, changed=None):
    from mainline_cli.agents import BLIND_TESTER, ClaudeAgent
    from mainline_cli.mainline import Mainline
    from mainline_cli.sign_in import SignIn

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
    repo = GitRepo(os.getcwd() if cwd is None else cwd)
    signed_in = (sign_in or SignIn)(args.server, say)
    try:
        mainline = Mainline(connect=signed_in.connect, say=say)
        story = mainline.story(args.story_id)
        feature = mainline.feature_file(args.story_id)
        scenario = next((found for found in scenarios_in(feature) if found.name == args.scenario), None)
        if scenario is None:
            names = ", ".join(f"'{found.name}'" for found in scenarios_in(feature))
            say(f"'{args.scenario}' is not a scenario of '{story['title']}'. Its scenarios are: {names}.")
            return 2
        repo.place_feature(story, feature)
        folder = repo.tester_copy()
        layout = dataclasses.replace(repo.layout, root=str(folder.root), tests=tuple(repo.tester_may_read()),
                                     all_readable=True)
        tester = ClaudeAgent("tester", layout, model=args.model, commands={}, record=mainline.record,
                             say=say, client=claude, prompt=BLIND_TESTER, own_tools=True)
        ran = tester.work_on(story, scenario, feature, brief={**repo.tester_brief(), "existing_tests_stay": True})
    finally:
        signed_in.close()
    say(f"The tester worked on '{scenario.name}' with {ran['model']} for ${ran['cost_usd']:.2f}, in {folder.root}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
