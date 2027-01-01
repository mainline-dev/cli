"""The repository the runner works in, as its .mainline.toml describes it:
which branch is trunk, and under [tests] where acceptance tests go and how
they are named, the commands that run one scenario (run_one) and the full
suite (run_all), the DSL files, what the tester may edit (and so the builder
may not), and the folders holding test code. In run_one, {feature} is the
feature file's path and {scenario} the scenario's name, each quoted for the
shell.

Mainline's feature files go in .mainline/features, which the runner adds to
the clone's own .git/info/exclude, so git never sees them and they are never
committed: Mainline keeps the scenarios, the repository keeps the tests."""

import glob
import io
import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import tarfile
import tempfile
import tomllib

from mainline_cli.guards import Layout

CONFIG = ".mainline.toml"
FOLDERS = ["test", "tests", "spec", "features"]


class NotReady(Exception):
    pass


class TesterCopy:
    def __init__(self, root):
        self.root = root
        self.started = {}

    def remove(self):
        shutil.rmtree(self.root, ignore_errors=True)


class GitRepo:
    def __init__(self, root):
        self.root = os.path.abspath(root)
        path = os.path.join(self.root, CONFIG)
        if not os.path.exists(path):
            raise NotReady(f"Add a {CONFIG} to the repository first. See the README for what goes in it.")
        with open(path, "rb") as config:
            self.config = tomllib.load(config)
        self.tests = self.config.get("tests", {})
        missing = [name for name, there in (("trunk", "trunk" in self.config),
                                            ("tests.run_one", "run_one" in self.tests),
                                            ("tests.run_all", "run_all" in self.tests)) if not there]
        if missing:
            raise NotReady(f"{CONFIG} needs {', '.join(missing)}.")
        self.layout = Layout(
            root=self.root,
            steps=tuple(self.tests.get("tester_may_edit", ["features/step_definitions"])),
            tests=tuple(self.tests.get("folders", FOLDERS)),
        )
        self.feature_path = None

    @property
    def commands(self):
        return {"scenario": self.tests["run_one"], "suite": self.tests["run_all"]}

    @property
    def remote(self):
        return self._git("remote", "get-url", "origin")

    def tests_setup_problem(self):
        """What the [tests] section names that the repository doesn't have:
        a path, a DSL pattern matching no file, or a command that isn't in
        the repository or on the PATH. None when everything is there."""
        missing = []
        paths = [self.tests["acceptance"]] if "acceptance" in self.tests else []
        paths += self.tests.get("tester_may_edit", [])
        missing += [path for path in paths if not os.path.exists(os.path.join(self.root, path))]
        missing += [pattern for pattern in self.tests.get("dsl", [])
                    if not glob.glob(os.path.join(self.root, pattern), recursive=True)]
        missing += [program for program in map(_program, self.commands.values()) if not self._runnable(program)]
        if not missing:
            return None
        return f"{CONFIG} names what the repository doesn't have: {', '.join(missing)}."

    def _runnable(self, program):
        if "/" in program:
            return os.path.exists(os.path.join(self.root, program))
        return shutil.which(program) is not None

    def dsl_steps(self):
        """Every public step in the files the dsl patterns match, with its
        arguments, in the order the files define them."""
        steps = []
        for pattern in self.tests.get("dsl", []):
            for path in sorted(glob.glob(os.path.join(self.root, pattern), recursive=True)):
                steps += _public_steps(pathlib.Path(path).read_text(errors="replace"))
        return list(dict.fromkeys(steps))

    def tester_brief(self):
        return {
            "acceptance": self.tests.get("acceptance"),
            "naming": self.tests.get("naming"),
            "tester_may_edit": list(self.tests.get("tester_may_edit", [])),
            "dsl_steps": self.dsl_steps(),
        }

    def not_ready(self):
        problem = self.tests_setup_problem()
        if problem:
            return problem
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
        self._exclude(".mainline/")
        os.makedirs(os.path.join(self.root, self.layout.features), exist_ok=True)
        self.use_feature(story["id"])
        with open(os.path.join(self.root, self.feature_path), "w") as file:
            file.write(feature)
        return self.feature_path

    def scenario_passes(self, scenario):
        return self.run_one(scenario.name)[0]

    def suite_passes(self):
        return self._passes(self.tests["run_all"])

    def existing_tests_changed(self):
        """Each test file already in HEAD that has lost or changed a line, with
        the tests those lines were in. Adding lines changes nothing a test
        already promises; anything else might."""
        changed = []
        for path in self._git("diff", "--name-only", "HEAD").splitlines():
            if not self.layout.is_test(path):
                continue
            removed = _removed_lines(self._git("diff", "-U0", "HEAD", "--", path))
            if removed:
                before = self._git("show", f"HEAD:{path}").splitlines()
                tests = list(dict.fromkeys(_test_around(before, line) for line in removed))
                changed.append({"file": path, "tests": tests})
        return changed

    def weakened_tests(self):
        """Lines added to test files, new files included, that switch a test
        off or assert nothing: skip, pending, xit, a bare return, or an
        assertion that is always true."""
        found = []
        for path, line in self._added_test_lines():
            why = _weakens(line)
            if why:
                found.append({"file": path, "line": line.strip(), "why": why})
        return found

    def _added_test_lines(self):
        for path in self._git("diff", "--name-only", "HEAD").splitlines():
            if self.layout.is_test(path):
                for line in self._git("diff", "-U0", "HEAD", "--", path).splitlines():
                    if line.startswith("+") and not line.startswith("+++"):
                        yield path, line[1:]
        for path in self._git("ls-files", "--others", "--exclude-standard").splitlines():
            if self.layout.is_test(path):
                for line in pathlib.Path(self.root, path).read_text(errors="replace").splitlines():
                    yield path, line

    def landed(self, message):
        """Whether trunk has a commit with exactly this message."""
        return message in self._git("log", self.config["trunk"], "--format=%s").splitlines()

    def existing_tests_extended(self):
        """Each test file already in HEAD that gained lines, with the tests
        the new lines are in, for the walkthrough."""
        extended = []
        for path in self._git("diff", "--name-only", "HEAD").splitlines():
            if not self.layout.is_test(path):
                continue
            added = _added_lines(self._git("diff", "-U0", "HEAD", "--", path))
            if added:
                now = pathlib.Path(self.root, path).read_text(errors="replace").splitlines()
                extended.append({"file": path, "tests": list(dict.fromkeys(_test_around(now, n) for n in added))})
        return extended

    def advice(self):
        """What the [tests] advice command says, such as Slopbouncer's
        findings, for a person to read. Never a gate."""
        command = self.tests.get("advice")
        if not command:
            return None
        # nosemgrep: python.lang.security.audit.subprocess-shell-true.subprocess-shell-true
        done = subprocess.run(command, check=False, shell=True, cwd=self.root, capture_output=True, text=True)
        return (done.stdout + done.stderr).strip() or None

    def note_walkthrough(self, story, entry):
        """Adds a landed scenario to the story's walkthrough notes, which git
        never sees: the existing tests it changed, why, and any advice."""
        self._exclude(".mainline/")
        path = pathlib.Path(self.root, ".mainline", "walkthrough", f"{story['id'][:8].upper()}.md")
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = [] if path.exists() else [f"# {story['title']}", ""]
        lines += [f"## {entry['scenario']} ({entry['sha']})", "", "Existing tests changed:"]
        lines += [f"- {change['file']}: {change['test']}: {change['reason']}" for change in entry["changed_tests"]]
        if not entry["changed_tests"]:
            lines.append("- None")
        if entry.get("advice"):
            lines += ["", "Advice:", "", entry["advice"]]
        with path.open("a") as notes:
            notes.write("\n".join(lines) + "\n\n")

    def tester_copy(self):
        """A plain folder, outside the repository and without git, holding
        only what [tests] tester_may_read names (the test folders unless it
        says otherwise), as last committed and without anything
        tester_may_not_read names inside them, and Mainline's feature file. The
        tester works there, so the application's source isn't there to read,
        nor any history to read it from."""
        copy = TesterCopy(pathlib.Path(tempfile.mkdtemp(prefix="mainline-tester-")))
        there = [path for path in self.tester_may_read() if self._git("ls-tree", "--name-only", "HEAD", "--", path)]
        if there:
            archive = subprocess.run(["git", "archive", "--format=tar", "HEAD", "--", *there],
                                     cwd=self.root, capture_output=True, check=True).stdout
            with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
                tar.extractall(copy.root, filter="data")
        for held_back in self.tests.get("tester_may_not_read", []):
            shutil.rmtree(copy.root / held_back, ignore_errors=True)
            (copy.root / held_back).unlink(missing_ok=True)
        if self.feature_path:
            target = copy.root / self.feature_path
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(pathlib.Path(self.root, self.feature_path), target)
        copy.started = {str(path.relative_to(copy.root)): path.read_bytes()
                        for path in copy.root.rglob("*") if path.is_file()}
        return copy

    def tester_may_read(self):
        """The paths a tester may read: what [tests] tester_may_read names,
        or the test folders when it names nothing."""
        return self.tests.get("tester_may_read", list(self.layout.tests))

    def copy_back(self, copy):
        """Brings the tester's changes in the test folders back into the
        repository, new and deleted files too. Anything else it changed,
        Mainline's feature file included, stays behind; those paths are
        returned."""
        now = {str(path.relative_to(copy.root)): path for path in copy.root.rglob("*") if path.is_file()}
        changed = [path for path in now if copy.started.get(path) != now[path].read_bytes()]
        deleted = [path for path in copy.started if path not in now]
        left_out = []
        for path in sorted(changed + deleted):
            if not self.layout.is_test(path) or self.layout.is_feature(path):
                left_out.append(path)
                continue
            target = pathlib.Path(self.root, path)
            if path in deleted:
                target.unlink(missing_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(now[path], target)
        return left_out

    def run_one(self, name):
        """Runs one scenario in the repository: whether it passed, and
        everything the command printed."""
        command = self.tests["run_one"].format(
            feature=shlex.quote(self.feature_path or ""), scenario=shlex.quote(name))
        # nosemgrep: python.lang.security.audit.subprocess-shell-true.subprocess-shell-true
        done = subprocess.run(command, check=False, shell=True, cwd=self.root, capture_output=True, text=True)
        return done.returncode == 0, done.stdout + done.stderr

    def stashed(self, message):
        """Whether a stash has exactly this message."""
        subjects = self._git("stash", "list", "--format=%s").splitlines()
        return any(subject == message or subject.endswith(f": {message}") for subject in subjects)

    def run_log(self, started):
        """Where a run started at this time keeps its log, which git never sees."""
        self._exclude(".mainline/")
        return os.path.join(self.root, ".mainline", "runs", f"{started:%Y-%m-%dT%H-%M-%S}.log")

    def remember_story(self, story):
        os.makedirs(os.path.dirname(self._story_file), exist_ok=True)
        pathlib.Path(self._story_file).write_text(json.dumps({"id": story["id"], "title": story["title"]}))

    def story_in_progress(self):
        if not os.path.exists(self._story_file):
            return None
        return json.loads(pathlib.Path(self._story_file).read_text())

    def forget_story(self):
        if os.path.exists(self._story_file):
            os.remove(self._story_file)

    @property
    def _story_file(self):
        self._exclude(".mainline/")
        return os.path.join(self.root, ".mainline", "story")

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
        # nosemgrep: python.lang.security.audit.subprocess-shell-true.subprocess-shell-true
        return subprocess.run(command, check=False, shell=True, cwd=self.root, capture_output=True).returncode == 0

    def _git(self, *args):
        done = subprocess.run(["git", *args], cwd=self.root, capture_output=True, text=True, check=True)
        return done.stdout.strip()


HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+")
ADDED_HUNK = re.compile(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@")
TEST_NAMES = [
    re.compile(r"""^\s*(?:it|test|specify|scenario)\s*\(?\s*(['"`])(.+?)\1"""),
    re.compile(r"^\s*(?:async\s+)?def\s+(test_\w+)"),
    re.compile(r"^\s*Scenario(?: Outline)?:\s*(.+?)\s*$"),
]
DEFINITION = re.compile(r"^\s*(?:async\s+)?def\s+([\w?!.]+)")


def _removed_lines(diff):
    """The line numbers, in HEAD, of every line a -U0 diff removes."""
    removed = []
    for line in diff.splitlines():
        hunk = HUNK.match(line)
        if hunk:
            start, count = int(hunk.group(1)), int(hunk.group(2) if hunk.group(2) is not None else 1)
            removed.extend(range(start, start + count))
    return removed


def _added_lines(diff):
    """The line numbers, in the working tree, of every line a -U0 diff adds."""
    added = []
    for line in diff.splitlines():
        hunk = ADDED_HUNK.match(line)
        if hunk:
            start, count = int(hunk.group(1)), int(hunk.group(2) if hunk.group(2) is not None else 1)
            added.extend(range(start, start + count))
    return added


def _test_around(lines, number):
    """The name of the test a line is in, or failing that the method."""
    method = None
    for line in reversed(lines[:number]):
        for pattern in TEST_NAMES:
            found = pattern.match(line)
            if found:
                return found.groups()[-1]
        if method is None and (found := DEFINITION.match(line)):
            method = found.group(1)
    return method or "outside any test"


STRINGS = re.compile(r"""'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*"|`[^`]*`""")
WEAKENING = [
    ("skip", re.compile(r"\bskip\b|\.skip\b|@skip\b")),
    ("pending", re.compile(r"\bpending\b")),
    ("switched off", re.compile(r"\bx(?:it|describe|context|test|specify)\b")),
    ("early return", re.compile(r"^\s*return\s*(?:$|if\b|unless\b|nil\s*$|None\s*$)")),
    ("always true", re.compile(
        r"\bassert\s*\(?\s*(?:true|True|1)\s*\)?\s*$"
        r"|\brefute\s*\(?\s*(?:false|nil|False|None)\s*\)?\s*$"
        r"|\bassert_nil\s*\(?\s*nil\b"
        r"|\bassert_equal\s*\(?\s*([^,\s]+)\s*,\s*\1\s*\)?\s*$"
        r"|\bassert\s+([^=\s]+)\s*==\s*\2\s*$"
        r"|\bexpect\(\s*(?:true|1)\s*\)")),
]


def _weakens(line):
    code = STRINGS.sub("''", line)
    for statement in code.split(";"):
        for why, pattern in WEAKENING:
            if pattern.search(statement):
                return why
    return None


def _program(command):
    """The program a command runs: its first word, with placeholders filled."""
    words = shlex.split(command.replace("{scenario}", "x").replace("{feature}", "x"))
    return words[0] if words else ""


STEP = re.compile(r"^\s*def\s+(?:self\.)?([A-Za-z]\w*[?!]?)\s*(?:\((.*?)\)|\s+([^=]*?))?\s*(?:=.*|:\s*(?:#.*)?)?$")
VISIBILITY = re.compile(r"^\s*(private|protected|public)\s*$")


def _public_steps(source):
    """Public method names with their arguments, from Ruby or Python: Ruby
    stops at a bare private or protected, Python leaves out names starting
    with an underscore, and both leave out self and cls."""
    steps, public = [], True
    for line in source.splitlines():
        visibility = VISIBILITY.match(line)
        if visibility:
            public = visibility.group(1) == "public"
            continue
        found = STEP.match(line)
        if not (found and public):
            continue
        arguments = [arg.strip() for arg in (found.group(2) or found.group(3) or "").split(",")]
        arguments = [arg for arg in arguments if arg and arg not in ("self", "cls")]
        steps.append(f"{found.group(1)}({', '.join(arguments)})" if arguments else found.group(1))
    return steps
