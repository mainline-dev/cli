"""What the refactorer is asked, and what is kept of its answer.

It works in two steps. First it suggests refactorings in the application code
a story touched, and changes nothing. Each suggestion quotes the code it is
about, and one whose quote is not there is dropped, as a reviewer's is. Then a
developer picks, and each pick is a run of its own that makes that one
refactoring with the tests locked."""

import json
import os
import re

from mainline_cli import quotes, review

MOST = 5
PICK = {"refactoring": str, "what": str, "reason": str, "path": str, "line": int}
TOUCHED = re.compile(r"^\+\+\+ b/(.+?)\t?$", re.MULTILINE)

SUGGEST = f"""You are the refactorer. A story is finished and its test suite passes. Suggest at most {MOST} \
refactorings that would make the code it touched easier to read and to change, most worthwhile first. A developer \
picks which of them to do. You change nothing and run nothing.

You are given the story's scenarios and its diff, and you can read the checkout the diff was made in. Suggest only \
refactorings in application code that the diff touched. Read the code around it first, because the best refactoring \
is often to use what is already there.

A refactoring changes how the code is arranged and never what it does. Each suggestion is one step that leaves the \
suite passing by itself, without a change to any test.

Each suggestion has:
- refactoring: the usual name of the refactoring, such as Extract Function, Move Function or Rename Variable.
- what: what it would do here, in one plain sentence.
- reason: what is hard to read or to change today, in one plain sentence.
- path: the file's path from the top of the checkout.
- quote: at least one whole line, copied exactly from that file as it is now. A suggestion whose quote isn't found \
there is thrown away.

Never put code in what or reason beyond the names of things: those words are kept, and the team's code is not.

Fewer is better. Leave out matters of taste, and abstractions for needs the code doesn't have yet. If the code is \
fine as it is, suggest nothing."""

DO = """You are the refactorer. A developer picked one refactoring from those that were suggested. Make that \
refactoring, all of it, and no other.

What the code does stays exactly the same. Change every place the refactoring reaches, such as each caller of \
something you rename: search for them. Leave everything else as it is, even where you see more to tidy.

The tests are locked: you can read them and not change them. If the refactoring can't be made without changing a test, \
a file you may not edit, or what the code does, make no change. If you find that out halfway, put back what you \
changed. You can't delete or rename a file.

Do not run anything and do not commit. When you finish, the whole test suite is run. If it fails, your change is \
undone.

When you finish, hand in:
- done: whether the refactoring is made, all of it.
- said: in one or two plain sentences, what you changed, or why you stopped."""


def _form(**properties):
    return {"type": "object", "properties": properties, "required": list(properties)}


_TEXT = {"type": "string"}
SUGGESTIONS = _form(
    refactorings={
        "description": f"At most {MOST}, most worthwhile first",
        "type": "array",
        "items": {
            "type": "object",
            "required": ["refactoring", "what", "reason", "path", "quote"],
            "properties": {"refactoring": _TEXT, "what": _TEXT, "reason": _TEXT, "path": _TEXT, "quote": _TEXT},
        },
    }
)
FINISHED = _form(done={"type": "boolean"}, said=_TEXT)


class NotAPick(Exception):
    pass


def suggest_question(given, diff):
    """What the refactorer is asked about one story."""
    return review.question(given, diff) + f"\nYou may suggest refactorings in: {', '.join(given.may_suggest_in)}.\n"


def checked(suggested, given, diff, folder):
    """The suggestions that are about code the story touched and may be
    tidied, and how many were dropped. Only the first few are kept."""
    touched = set(TOUCHED.findall(diff))
    kept = []
    for one in suggested:
        path = os.path.normpath(one["path"])
        line = quotes.line_in_file(one["quote"], path, folder)
        if line and path in touched and given.may_suggest(path):
            kept.append(
                {
                    "refactoring": one["refactoring"],
                    "what": one["what"],
                    "reason": one["reason"],
                    "path": path,
                    "line": line,
                }
            )
    return kept[:MOST], len(suggested) - len(kept)


def read_pick(text):
    """One suggestion, as the refactorer made it."""
    try:
        pick = json.loads(text or "")
    except ValueError:
        pick = None
    if not isinstance(pick, dict) or any(not isinstance(pick.get(part), kind) for part, kind in PICK.items()):
        raise NotAPick("Give the developer's pick: one suggestion, as the refactorer made it.")
    return {part: pick[part] for part in PICK}


def do_question(given, pick):
    """What the refactorer is asked about one pick."""
    plays = "".join(f"- {play}\n" for play in given.plays)
    return (
        f"Story: {given.story['title']}\n\nThe refactoring to make: {pick['refactoring']}\n"
        f"Where: {pick['path']}, line {pick['line']}\nWhat it does: {pick['what']}\nWhy: {pick['reason']}\n\n"
        + (f"The team's plays:\n\n{plays}\n" if plays else "")
        + f"You may edit only: {', '.join(given.may_edit)}.\n"
    )
