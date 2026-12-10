"""A job: everything one specialist run is given. Mainline writes it, the
main agent carries it unchanged, and the launcher reads it to decide what
the specialist's container may see.

  mainline-specialist mounts JOB --checkout PATH --seen-at PATH
      print the `docker run` arguments, one to a line, that mount the job's
      paths from the checkout at /work and mask the folders held back,
      then the image to run, then the capability
  mainline-specialist commits JOB
      print the commits of the story the job covers, one to a line, or
      nothing when the job is to do one refactoring
  mainline-specialist check JOB
      read the paths a run changed, one to a line, and fail if any is
      outside the paths the job lets it edit"""

import argparse
import dataclasses
import json
import os
import re

FIELDS = ("capability", "image", "story", "expected", "model", "plays", "may_read", "may_not_read", "may_edit")
# A tester or a builder works on one scenario. A reviewer reads a whole story,
# and so does a refactorer to suggest. What it then does is one pick.
A_STORY = ("scenarios", "commits")
ONE_SCENARIO = ("scenario",)
STEPS = {"suggest": ("step", *A_STORY), "do": ("step",)}
FULL_HASH = re.compile(r"[0-9a-f]{40}")
WORK = "/work"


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
        return cls(**{field: given[field] for field in wanted}, signature=given.get("signature"))

    def may_change(self, path):
        return self.step != "suggest" and self.is_editable(path)

    def is_editable(self, path):
        """Whether the path is in the code the job is about, though a step
        that only suggests may not change it."""
        return any(_inside(path, editable) for editable in self.may_edit)

    def mounts(self, checkout, seen_at):
        """The `docker run` arguments for this job. `checkout` is the
        repository's path on the developer's machine, `seen_at` is where
        this program can see it. A path the checkout lacks is passed over:
        Docker would create it there otherwise."""
        if not any(os.path.exists(os.path.join(seen_at, path)) for path in self.may_read):
            raise NotAJob(f"None of the job's paths ({', '.join(self.may_read)}) is in the checkout at {checkout}, "
                          "as Docker sees it. Is the checkout in a folder Docker may mount?")
        arguments = []
        for path in self.may_read:
            if os.path.exists(os.path.join(seen_at, path)):
                readonly = "" if self.may_change(path) else ",readonly"
                arguments += ["--mount", f"type=bind,source={checkout}/{path},target={WORK}/{path}{readonly}"]
        for path in self.may_not_read:
            there = os.path.join(seen_at, path)
            if os.path.isfile(there):
                raise NotAJob(f"{path} is a file. Only a folder can be held back: move it into one of its own.")
            if os.path.isdir(there) and any(_inside(path, readable) for readable in self.may_read):
                arguments += ["--tmpfs", f"{WORK}/{path}:ro"]
        return arguments


def _covers(given, path):
    """The fields that say what this capability's job covers."""
    capability = given.get("capability")
    if capability == "reviewer":
        return A_STORY
    if capability != "refactorer":
        return ONE_SCENARIO
    if given.get("step") not in STEPS:
        raise NotAJob(f"{path} is not a whole job: a refactorer's step is {' or '.join(STEPS)}.")
    return STEPS[given["step"]]


def _inside(path, folder):
    path, folder = os.path.normpath(path), os.path.normpath(folder)
    return folder == "." or path == folder or path.startswith(folder + os.sep)


def mounts(argv, say):
    parse = argparse.ArgumentParser(prog="mainline-specialist mounts")
    parse.add_argument("job")
    parse.add_argument("--checkout", required=True, help="the repository's path on the developer's machine")
    parse.add_argument("--seen-at", required=True, help="where this program can see that repository")
    args = parse.parse_args(argv)
    try:
        job = Job.read(args.job)
        arguments = job.mounts(args.checkout.rstrip("/"), args.seen_at)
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
