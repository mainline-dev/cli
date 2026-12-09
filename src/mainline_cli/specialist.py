"""The mainline-specialist command.

  mainline-specialist CAPABILITY STORY_ID   run one specialist on one story

A specialist starts fresh each time and takes its story from Mainline by
its ID. The tester works in a folder of its own, outside the repository and
without git, which holds the story's scenarios and the paths the repository
lets a tester read. The application's code isn't there to read."""

import argparse
import dataclasses
import os
import sys

from mainline_cli.cli import DEFAULT_MODEL, DEFAULT_SERVER
from mainline_cli.repo import GitRepo
from mainline_cli.scenarios import scenarios_in

CAPABILITIES = ["tester"]


def parser():
    parse = argparse.ArgumentParser(prog="mainline-specialist", description="Runs one specialist on one story.")
    parse.add_argument("--server", default=DEFAULT_SERVER, help=f"Mainline's MCP address (default {DEFAULT_SERVER})")
    parse.add_argument("--model", default=DEFAULT_MODEL, help=f"Claude model (default {DEFAULT_MODEL})")
    parse.add_argument("capability", choices=CAPABILITIES)
    parse.add_argument("story_id")
    return parse


def main(argv=None, env=None, cwd=None, say=print, sign_in=None, claude=None):
    from mainline_cli.agents import ClaudeAgent
    from mainline_cli.mainline import Mainline
    from mainline_cli.sign_in import SignIn

    args = parser().parse_args(sys.argv[1:] if argv is None else argv)
    repo = GitRepo(os.getcwd() if cwd is None else cwd)
    signed_in = (sign_in or SignIn)(args.server, say)
    try:
        mainline = Mainline(connect=signed_in.connect, say=say)
        story = mainline.story(args.story_id)
        feature = mainline.feature_file(args.story_id)
        repo.place_feature(story, feature)
        folder = repo.tester_copy()
        layout = dataclasses.replace(repo.layout, root=str(folder.root), tests=tuple(repo.tester_may_read()))
        tester = ClaudeAgent("tester", layout, model=args.model, commands=repo.commands, record=mainline.record,
                             say=say, client=claude)
        for scenario in scenarios_in(feature):
            tester.work_on(story, scenario, feature, brief=repo.tester_brief())
    finally:
        signed_in.close()
    say(f"The tester worked in {folder.root}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
