"""What the reviewer is asked, and what is kept of its answer.

The reviewer is given a story's scenarios, its plays and its diff, with the
commits' messages left out, and reads the checkout. It leaves heads-ups, each
with a quote from its source. A quote is looked for where the reviewer says it
is, and a heads-up whose quote is not there is dropped. The quote is then left
behind: what is kept says where the source is, so no code leaves with it."""

import os

MOST = 5

INSTRUCTIONS = f"""You are the reviewer. A story was built by somebody else, and a person is about to be walked \
through it. Leave them at most {MOST} heads-ups: the things most worth their attention, most important first.

You are given the story's scenarios and its diff, and you can read the checkout the diff was made in. You were not \
told how or why the builder made its choices. Judge what is there.

Look for what a passing test suite doesn't show: a scenario the change doesn't really meet, behaviour no test covers, \
a mistake a user would meet, a way of doing something that the code around it does differently, and code that the \
next change will trip over.

Each heads-up has:
- heads_up: what you found, in one plain sentence.
- reason: why it matters, in one or two plain sentences.
- source: what backs it up. It is code, a scenario, or a play.
- where: for code, the file's path from the top of the checkout. For a scenario, its name. For a play, leave it empty.
- quote: at least one whole line, copied exactly from that source as it is now. Quote a file in the checkout and not \
the diff. A heads-up whose quote isn't found in its source is thrown away.

Never put code in heads_up or reason: name the file or the behaviour instead. Those words are kept, and the team's \
code is not.

Fewer is better. Leave out praise, matters of taste and anything you aren't sure of after reading the code. If nothing \
is worth a person's time, leave no heads-ups.

You change nothing and run nothing."""

FORM = {"type": "json_schema", "schema": {
    "type": "object",
    "properties": {"heads_ups": {
        "description": f"At most {MOST}, most important first",
        "type": "array",
        "items": {"type": "object", "properties": {
            "heads_up": {"type": "string"}, "reason": {"type": "string"},
            "source": {"type": "string", "enum": ["code", "scenario", "play"]},
            "where": {"type": "string"}, "quote": {"type": "string"}},
            "required": ["heads_up", "reason", "source", "where", "quote"]},
    }},
    "required": ["heads_ups"],
}}


def question(given, diff):
    """What the reviewer is asked about one job."""
    scenarios = "\n\n".join(scenario["text"] for scenario in given.scenarios)
    plays = "".join(f"- {play}\n" for play in given.plays)
    return (f"Story: {given.story['title']}\n\nIts scenarios:\n\n{scenarios}\n\n"
            + (f"The team's plays:\n\n{plays}\n" if plays else "")
            + f"The diff, one commit after another:\n\n{diff}\n")


def checked(left, given, folder):
    """The heads-ups whose quotes check out, and how many were dropped
    because theirs don't. Only the first few are kept."""
    found = [(one, _source(one, given, folder)) for one in left]
    kept = [{"heads_up": one["heads_up"], "reason": one["reason"], "source": source}
            for one, source in found if source]
    return kept[:MOST], len(left) - len(kept)


def _source(one, given, folder):
    """Where the heads-up's quote is, or None when it isn't there."""
    where, quote = one["where"], one["quote"]
    if one["source"] == "code":
        line = _line_of(quote, _text_of(where, folder))
        return line and {"kind": "code", "path": os.path.normpath(where), "line": line}
    if one["source"] == "scenario":
        named = [scenario for scenario in given.scenarios if scenario["name"] == where]
        return {"kind": "scenario", "name": where} if any(_line_of(quote, each["text"]) for each in named) else None
    return next(({"kind": "play", "name": play} for play in given.plays if _line_of(quote, play)), None)


def _text_of(path, folder):
    """The file's text, or nothing for one outside the folder or unreadable."""
    root = os.path.realpath(folder)
    full = os.path.realpath(os.path.join(root, path))
    if os.path.isabs(path) or not full.startswith(root + os.sep):
        return ""
    try:
        with open(full, encoding="utf-8") as file:
            return file.read()
    except (OSError, UnicodeDecodeError):
        return ""


def _line_of(quote, text):
    """The number of the first line of the quote in the text, or None. How
    far each line is indented doesn't matter."""
    wanted = [line.strip() for line in quote.strip().splitlines()]
    lines = [line.strip() for line in text.splitlines()]
    if not wanted:
        return None
    for start in range(len(lines) - len(wanted) + 1):
        if all(want in line for want, line in zip(wanted, lines[start:])):
            return start + 1
    return None
