"""A job: everything one specialist run is given. Mainline writes it, the
main agent carries it unchanged, and the launcher reads it to decide what
the specialist's container may see.

  mainline-specialist mounts JOB --checkout PATH --seen-at PATH --hide-untracked
      read what git doesn't track in the checkout, and print the `docker run`
      arguments, one to a line, that mount the job's paths at /work and cover
      the folders held back and everything git doesn't track with something
      empty, then the image to run, then the capability
  mainline-specialist commits JOB
      print the commits of the story the job covers, one to a line, or
      nothing when the job is to do one refactoring
  mainline-specialist check JOB
      read the paths a run changed, one to a line, and fail if any is
      outside the paths the job lets it edit"""

import argparse
import csv
import dataclasses
import io
import json
import os
import re

from mainline_cli.providers import PROVIDERS

FIELDS = ("capability", "image", "story", "expected", "model", "plays", "may_read", "may_not_read", "may_edit")
# A tester or a builder works on one scenario. A reviewer and a security
# specialist read a whole story, and so does a refactorer to suggest. What it
# then does is one pick.
A_STORY = ("scenarios", "commits")
ONE_SCENARIO = ("scenario",)
READS_THE_STORY = ("reviewer", "security")
STEPS = {"suggest": ("step", *A_STORY), "do": ("step",)}
FULL_HASH = re.compile(r"[0-9a-f]{40}")
WORK = "/work"


OLD_TEST = ("file", "name")


class NotAJob(Exception):
    pass


@dataclasses.dataclass(frozen=True)
class Job:
    capability: str
    image: str  # the specialist's image and its exact version, so every machine runs the same one
    story: dict
    expected: str
    model: str
    plays: tuple
    may_read: tuple
    may_not_read: tuple
    may_edit: tuple
    scenario: dict | None = None
    scenarios: tuple = ()
    commits: tuple = ()
    step: str | None = None  # a refactorer's: suggest or do
    may_suggest_in: tuple = ()  # a refactorer's: the code it may suggest changes in, though it changes none itself
    old_test: dict | None = None  # a tester's: the older test to bring in line with the scenario, by its file and name
    provider: str = "anthropic"  # who serves the model; a job made before jobs said so is Anthropic's
    signature: object = None  # Mainline's, once it signs jobs; the launcher will check it

    @classmethod
    def read(cls, path):
        try:
            with open(path) as file:
                given = json.load(file)
        except (OSError, ValueError) as error:
            raise NotAJob(f"{path} is not a job file: {error}") from error
        wanted = FIELDS + _covers(given, path)
        missing = [field for field in wanted if field not in given]
        if missing:
            raise NotAJob(f"{path} is not a whole job: it has no {', '.join(missing)}.")
        provider = given.get("provider") or cls.provider
        if provider not in PROVIDERS:
            raise NotAJob(
                f"{path} is for the provider {provider!r}. A specialist runs on {', '.join(PROVIDERS)}. "
                "If Mainline offers it, the specialist's image is out of date."
            )
        return cls(
            **{field: given[field] for field in wanted},
            signature=given.get("signature"),
            provider=provider,
            # A job made before jobs said so may suggest where it may edit.
            may_suggest_in=given.get("may_suggest_in", given["may_edit"]),
            old_test=_old_test(given, path),
        )

    def may_change(self, path):
        """Whether a run may change the path. A step that only suggests
        changes nothing, whatever the job lists."""
        return self.step != "suggest" and _inside_any(path, self.may_edit)

    def may_suggest(self, path):
        """Whether the path is in the code a refactorer may suggest changes
        in."""
        return _inside_any(path, self.may_suggest_in)

    def mounts(self, checkout, seen_at, untracked):
        """The `docker run` arguments for this job. `checkout` is the
        repository's path on the developer's machine, `seen_at` is where
        this program can see it. A path the checkout lacks is passed over:
        Docker would create it there otherwise. `untracked` is what git
        doesn't track there, a folder ending in a slash: it may hold secrets,
        and what a specialist reads goes to the model."""
        if not any(os.path.exists(os.path.join(seen_at, path)) for path in self.may_read):
            raise NotAJob(
                f"None of the job's paths ({', '.join(self.may_read)}) is in the checkout at {checkout}, "
                "as Docker sees it. Is the checkout in a folder Docker may mount?"
            )
        arguments = []
        for path in self.may_read:
            if os.path.exists(os.path.join(seen_at, path)):
                if _inside_any(path, untracked):
                    raise NotAJob(
                        f"Git tracks nothing in {path}, so the {self.capability} would see nothing there. "
                        "Add it to git first."
                    )
                readonly = () if self.may_change(path) else ("readonly",)
                arguments += _mount("type=bind", f"source={checkout}/{path}", f"target={WORK}/{path}", *readonly)
        for path in self.may_not_read:
            there = os.path.join(seen_at, path)
            if os.path.isfile(there):
                raise NotAJob(f"{path} is a file. Only a folder can be held back: move it into one of its own.")
            if os.path.isdir(there) and _inside_any(path, self.may_read) and not _inside_any(path, untracked):
                arguments += _cover(path, a_folder=True)
        for path in untracked:
            there = os.path.join(seen_at, path)
            # A link holds nothing itself, and what it points to is covered
            # where that is.
            if os.path.islink(there) or not os.path.exists(there):
                continue
            if _depth(path, self.may_read) > _depth(path, self.may_not_read):
                arguments += _cover(path, a_folder=os.path.isdir(there))
        return arguments


def _old_test(given, path):
    """The older test the job is to update, or None for a job that isn't."""
    named = given.get("old_test")
    if named is None:
        return None
    if not isinstance(named, dict) or not all(isinstance(named.get(part), str) and named[part] for part in OLD_TEST):
        raise NotAJob(f"{path} is not a whole job: its old test needs a {' and a '.join(OLD_TEST)}.")
    return {part: named[part] for part in OLD_TEST}


def _covers(given, path):
    """The fields that say what this capability's job covers."""
    capability = given.get("capability")
    if capability in READS_THE_STORY:
        return A_STORY
    if capability != "refactorer":
        return ONE_SCENARIO
    if given.get("step") not in STEPS:
        raise NotAJob(f"{path} is not a whole job: a refactorer's step is {' or '.join(STEPS)}.")
    return STEPS[given["step"]]


def _inside(path, folder):
    path, folder = os.path.normpath(path), os.path.normpath(folder)
    return folder == "." or path == folder or path.startswith(folder + os.sep)


def _inside_any(path, folders):
    return any(_inside(path, folder) for folder in folders)


def _depth(path, folders):
    """How deep the nearest of the folders around the path is, or -1 with
    none. Docker puts the deeper mount on top."""
    around = [os.path.normpath(folder) for folder in folders if _inside(path, folder)]
    return max((0 if folder == "." else len(folder.split(os.sep)) for folder in around), default=-1)


def _mount(*parts):
    """One mount for `docker run`, which reads it as comma-separated values."""
    line = io.StringIO()
    csv.writer(line, lineterminator="").writerow(parts)
    return ["--mount", line.getvalue()]


def _cover(path, a_folder):
    """Something empty in the path's place, which can't be written."""
    target = f"target={WORK}/{os.path.normpath(path)}"
    if a_folder:
        return _mount("type=tmpfs", target, "readonly")
    return _mount("type=bind", "source=/dev/null", target, "readonly")


def _paths(listed):
    paths = [path for path in listed.split("\0") if path]
    for path in paths:
        if path.splitlines() != [path]:
            raise NotAJob(f"The name {path!r} runs over a line, so it can't be hidden. Rename it first.")
    return paths


def mounts(argv, untracked, say):
    parse = argparse.ArgumentParser(prog="mainline-specialist mounts")
    parse.add_argument("job")
    parse.add_argument("--checkout", required=True, help="the repository's path on the developer's machine")
    parse.add_argument("--seen-at", required=True, help="where this program can see that repository")
    parse.add_argument(
        "--hide-untracked",
        action="store_true",
        help="hide the paths on standard input, each ending in a NUL, as `git ls-files -z` lists them",
    )
    args = parse.parse_args(argv)
    if not args.hide_untracked:
        say("This launcher doesn't say which files git tracks, so the others can't be hidden. Update the launcher.")
        return 2
    try:
        job = Job.read(args.job)
        arguments = job.mounts(args.checkout.rstrip("/"), args.seen_at, _paths(untracked()))
    except NotAJob as refusal:
        say(str(refusal))
        return 2
    for argument in [*arguments, job.image, job.capability]:
        say(argument)
    return 0


def commits(argv, say):
    parse = argparse.ArgumentParser(prog="mainline-specialist commits")
    parse.add_argument("job")
    args = parse.parse_args(argv)
    try:
        job = Job.read(args.job)
    except NotAJob as refusal:
        say(str(refusal))
        return 2
    if job.step == "do":
        return 0
    # The launcher hands these to git, so nothing but a hash gets through.
    if not job.commits or not all(FULL_HASH.fullmatch(str(commit)) for commit in job.commits):
        say("The job's commits are not all full hashes.")
        return 2
    for commit in job.commits:
        say(commit)
    return 0


def check(argv, changed, say):
    parse = argparse.ArgumentParser(prog="mainline-specialist check")
    parse.add_argument("job")
    args = parse.parse_args(argv)
    try:
        job = Job.read(args.job)
    except NotAJob as refusal:
        say(str(refusal))
        return 2
    outside = [path for path in changed.splitlines() if path and not job.may_change(path)]
    if outside:
        say(f"The {job.capability} may not change these, and did:")
        for path in outside:
            say(f"  {path}")
        return 1
    return 0
