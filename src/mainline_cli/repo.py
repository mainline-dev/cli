"""The repository the runner works in, as its .mainline.toml describes it:
where the step definitions are, which folders hold tests,
the command that runs one scenario, the one that runs the full suite, and
which branch is trunk. In the scenario command, {feature} is the feature
file's path and {scenario} the scenario's name, each quoted for the shell.

Mainline's feature files go in .mainline/features, which the runner adds to
the clone's own .git/info/exclude, so git never sees them and they are never
committed: Mainline keeps the scenarios, the repository keeps the tests."""

import os
import pathlib
import shlex
import subprocess
import tomllib

from mainline_cli.guards import Layout

CONFIG = ".mainline.toml"
NEEDED = ("trunk", "scenario", "suite")


class NotReady(Exception):
    pass


class GitRepo:
    def __init__(self, root):
        self.root = os.path.abspath(root)
        path = os.path.join(self.root, CONFIG)
        if not os.path.exists(path):
            raise NotReady(f"Add a {CONFIG} to the repository first. See the README for what goes in it.")
        with open(path, "rb") as config:
            self.config = tomllib.load(config)
        missing = [key for key in NEEDED if key not in self.config]
        if missing:
            raise NotReady(f"{CONFIG} needs {', '.join(missing)}.")
        steps = self.config.get("steps", "features/step_definitions")
        self.layout = Layout(
            root=self.root,
            steps=steps if isinstance(steps, str) else tuple(steps),
            tests=tuple(self.config.get("tests", ["features", "test", "tests", "spec"])),
        )
        self.feature_path = None

    @property
    def remote(self):
        return self._git("remote", "get-url", "origin")

    def not_ready(self):
        if self._git("status", "--porcelain"):
            return "Commit or put away your changes first."
        if self._git("branch", "--show-current") != self.config["trunk"]:
            return f"Switch to {self.config['trunk']} first."
        return None

    def use_feature(self, story_id):
        """The story's feature file, where the runner puts Mainline's copy."""
        self.feature_path = os.path.join(self.layout.features, f"{story_id[:8].lower()}.feature")
        return self.feature_path

    def place_feature(self, story, feature):
        self._exclude(self.layout.features.split("/")[0] + "/")
        os.makedirs(os.path.join(self.root, self.layout.features), exist_ok=True)
        self.use_feature(story["id"])
        with open(os.path.join(self.root, self.feature_path), "w") as file:
            file.write(feature)
        return self.feature_path

    def scenario_passes(self, scenario):
        command = self.config["scenario"].format(
            feature=shlex.quote(self.feature_path or ""), scenario=shlex.quote(scenario.name))
        return self._passes(command)

    def suite_passes(self):
        return self._passes(self.config["suite"])

    def put_away(self, message):
        """Stashes everything the run changed, new files too, so the next run
        starts clean. Mainline's feature files are excluded, so they stay."""
        if self._git("status", "--porcelain"):
            self._git("stash", "push", "--include-untracked", "-m", message)

    def commit_to_trunk(self, message):
        if self._git("branch", "--show-current") != self.config["trunk"]:
            raise NotReady(f"Not on {self.config['trunk']}, so nothing was committed.")
        self._git("add", "-A")
        self._git("commit", "-q", "-m", message)
        return self._git("rev-parse", "--short", "HEAD")

    def _exclude(self, pattern):
        exclude = os.path.join(self.root, self._git("rev-parse", "--git-path", "info/exclude"))
        os.makedirs(os.path.dirname(exclude), exist_ok=True)
        kept = pathlib.Path(exclude).read_text().splitlines() if os.path.exists(exclude) else []
        if pattern not in kept:
            with open(exclude, "a") as file:
                file.write(("\n" if kept and kept[-1] else "") + pattern + "\n")

    def _passes(self, command):
        return subprocess.run(command, check=False, shell=True, cwd=self.root, capture_output=True).returncode == 0

    def _git(self, *args):
        done = subprocess.run(["git", *args], cwd=self.root, capture_output=True, text=True, check=True)
        return done.stdout.strip()
