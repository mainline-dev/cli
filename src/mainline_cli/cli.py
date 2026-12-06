"""The mainline command.

  mainline login                     sign in to Mainline in the browser
  mainline run [--model MODEL]       claim the next story handed to an agent and work through it
  mainline scenarios STORY_ID        put the story's feature file from Mainline in the repository
  mainline check-red STORY_ID NAME   succeed only while the scenario fails, before code is written
"""

import argparse
import logging
import os
import sys

from mainline_cli.repo import GitRepo, NotReady
from mainline_cli.scenarios import Scenario

DEFAULT_MODEL = "claude-opus-5-5"
DEFAULT_SERVER = "https://mainline.dev/mcp"


def parser():
    parse = argparse.ArgumentParser(prog="mainline", description="Runs stories handed to a coding agent in Mainline.")
    parse.add_argument("--server", default=DEFAULT_SERVER, help=f"Mainline's MCP address (default {DEFAULT_SERVER})")
    commands = parse.add_subparsers(dest="command", required=True)
    commands.add_parser("login", help="sign in to Mainline in the browser")
    run = commands.add_parser("run", help="claim the next story handed to an agent and work through it")
    run.add_argument("--model", default=DEFAULT_MODEL, help=f"Claude model for both agents (default {DEFAULT_MODEL})")
    run.add_argument("--story", help="pick up this story, claimed before, instead of claiming the next one")
    scenarios = commands.add_parser("scenarios", help="put a story's feature file from Mainline in the repository")
    scenarios.add_argument("story_id")
    red = commands.add_parser("check-red", help="succeed only while a scenario fails")
    red.add_argument("story_id")
    red.add_argument("scenario")
    return parse


def main(argv=None, env=None, cwd=None, say=print, sign_in=None):
    from mainline_cli.sign_in import SignIn, SignInRefused

    args = parser().parse_args(sys.argv[1:] if argv is None else argv)
    args.sign_in = sign_in or SignIn
    env = os.environ if env is None else env
    cwd = os.getcwd() if cwd is None else cwd
    logging.getLogger("mcp").addHandler(logging.NullHandler())
    logging.getLogger("mcp").propagate = False
    try:
        return COMMANDS[args.command](args, env, cwd, say)
    except NotReady as problem:
        say(str(problem))
        return 2
    except BaseException as error:
        refused = _found(error, SignInRefused)
        if refused is None:
            raise
        say(f"Mainline didn't sign the CLI in ({refused}), so nothing was kept.")
        return 1


def _found(error, kind):
    """The error of this kind, even inside the exception groups the MCP
    client raises."""
    if isinstance(error, kind):
        return error
    for inner in getattr(error, "exceptions", ()):
        found = _found(inner, kind)
        if found is not None:
            return found
    return None


def login(args, env, cwd, say):
    from mainline_cli.mainline import Mainline

    sign_in = signed_in(args, say)
    try:
        ready = Mainline(connect=sign_in.connect, say=say).can_claim()
    finally:
        sign_in.close()
    if not ready:
        sign_in.storage.forget()
        return 1
    say("Signed in to Mainline.")
    return 0


def run(args, env, cwd, say):
    if not env.get("ANTHROPIC_API_KEY"):
        say("Set ANTHROPIC_API_KEY in the environment first. The runner reads it from there and nowhere else.")
        return 2
    repo = GitRepo(cwd)

    from mainline_cli.agents import ClaudeAgent
    from mainline_cli.mainline import Mainline
    from mainline_cli.runner import Runner

    sign_in = signed_in(args, say)
    try:
        mainline = Mainline(connect=sign_in.connect, say=say, landed=repo.landed)
        if args.story:
            repo.remember_story(mainline.story(args.story))
        def agent(role):
            return ClaudeAgent(role, repo.layout, model=args.model, commands=repo.commands, record=mainline.record,
                               say=say)

        Runner(mainline=mainline, tester=agent("tester"), builder=agent("builder"), repo=repo, say=say).run()
    finally:
        sign_in.close()
    return 0


def scenarios(args, env, cwd, say):
    from mainline_cli.mainline import Mainline

    repo = GitRepo(cwd)
    sign_in = signed_in(args, say)
    try:
        feature = Mainline(connect=sign_in.connect, say=say).feature_file(args.story_id)
    finally:
        sign_in.close()
    say(repo.place_feature({"id": args.story_id}, feature))
    return 0


def check_red(args, env, cwd, say):
    repo = GitRepo(cwd)
    repo.use_feature(args.story_id)
    if repo.scenario_passes(Scenario(args.scenario, "")):
        say(f"'{args.scenario}' passes before any code is written, so its steps test nothing.")
        return 1
    say(f"'{args.scenario}' fails, as it should before any code is written.")
    return 0


def signed_in(args, say):
    return args.sign_in(args.server, say)


COMMANDS = {"login": login, "run": run, "scenarios": scenarios, "check-red": check_red}

if __name__ == "__main__":
    sys.exit(main())
