"""The specialist's own file tools. It has no shell, so it finds its way round
its folder by listing and searching with these. They see the folder they are
given and nothing outside it.

A job may also name a single file to change. Claude's own tools write a new
file beside the old one and swap them, which can't be done where only the file
itself is writable, so there is a tool that changes it where it is."""

import os
import re

from claude_agent_sdk import create_sdk_mcp_server, tool

FOLDER = {"type": "string", "description": "A folder inside your working folder. Leave out for all of it."}
NAMES = ("mcp__files__list_files", "mcp__files__search_files")  # as Claude names them
EDIT = "mcp__files__edit_file"  # only where a job names a single file
MOST_FILES = 1000
MOST_LINES = 200
LONGEST_LINE = 300


class Refused(Exception):
    pass


def single(root, paths):
    """Those of the paths that are a file, not a folder."""
    return tuple(path for path in paths if os.path.isfile(os.path.join(root, path)))


class Folder:
    def __init__(self, root, alone=()):
        self.root = os.path.realpath(root)
        self.alone = alone

    def files(self, folder="."):
        """Every file under a folder, as paths from the working folder. A
        link is followed only when it stays inside."""
        start = self._inside(folder)
        if start is None or not os.path.isdir(start):
            raise Refused(f"'{folder}' is not a folder inside your working folder.")
        found = []
        for here, folders, names in os.walk(start):
            folders[:] = sorted(name for name in folders if self._inside(os.path.join(here, name)))
            found += [os.path.relpath(os.path.join(here, name), self.root) for name in names
                      if self._inside(os.path.join(here, name))]
        return sorted(found)

    def matches(self, pattern, folder="."):
        try:
            wanted = re.compile(pattern)
        except re.error as error:
            raise Refused(f"'{pattern}' is not a regular expression: {error}.") from error
        found = []
        for path in self.files(folder):
            try:
                with open(os.path.join(self.root, path), encoding="utf-8") as file:
                    found += [f"{path}:{number}: {line.rstrip()[:LONGEST_LINE]}"
                              for number, line in enumerate(file, 1) if wanted.search(line)]
            except (OSError, UnicodeDecodeError):
                continue
        return found

    def edit(self, path, old, new):
        """Changes one of the single files where it is, keeping its line
        endings."""
        real = self._inside(path)
        if real is None or real not in [self._inside(each) for each in self.alone]:
            raise Refused(f"'{path}' is not one of these: {', '.join(self.alone)}.")
        try:
            with open(real, encoding="utf-8", newline="") as file:
                text = file.read()
            times = text.count(old)
            if times != 1:
                raise Refused(f"The old text is in {path} {times} times. Give text that is there exactly once.")
            with open(real, "w", encoding="utf-8", newline="") as file:
                file.write(text.replace(old, new))
        except (OSError, UnicodeError) as error:
            raise Refused(f"{path} can't be changed: {error}.") from error

    def _inside(self, path):
        """The real path, or None for one outside the working folder."""
        real = os.path.realpath(os.path.join(self.root, path))
        return real if real == self.root or real.startswith(self.root + os.sep) else None


def _answer(lines, most, nothing):
    left_out = len(lines) - most
    if left_out > 0:
        lines = lines[:most] + [f"... and {left_out} more. Ask for one folder to see the rest."]
    return {"content": [{"type": "text", "text": "\n".join(lines) or nothing}]}


def _refusal(refused):
    return {"content": [{"type": "text", "text": str(refused)}], "is_error": True}


def server(root, alone=()):
    folder = Folder(root, alone)

    @tool("list_files", "List the files in your working folder, or in one folder inside it.",
          {"type": "object", "properties": {"folder": FOLDER}})
    async def list_files(args):
        try:
            return _answer(folder.files(args.get("folder") or "."), MOST_FILES, "")
        except Refused as refused:
            return _refusal(refused)

    @tool("search_files", "Find the lines in your working folder's files that match a regular expression.",
          {"type": "object", "properties": {"pattern": {"type": "string", "description": "A regular expression."},
                                            "folder": FOLDER}, "required": ["pattern"]})
    async def search_files(args):
        try:
            return _answer(folder.matches(args["pattern"], args.get("folder") or "."), MOST_LINES, "")
        except Refused as refused:
            return _refusal(refused)

    @tool("edit_file", f"Replace text in one of these files: {', '.join(alone)}. Use your Edit tool for any other.",
          {"type": "object", "properties": {
              "path": {"type": "string"},
              "old_text": {"type": "string", "description": "Text that is in the file exactly once."},
              "new_text": {"type": "string", "description": "What to put in its place."}},
           "required": ["path", "old_text", "new_text"]})
    async def edit_file(args):
        try:
            folder.edit(args["path"], args["old_text"], args["new_text"])
        except Refused as refused:
            return _refusal(refused)
        return _answer([], 1, f"Changed {args['path']}.")

    return create_sdk_mcp_server("files", tools=[list_files, search_files, *([edit_file] if alone else [])])
