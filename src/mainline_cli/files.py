"""The specialist's own tools for finding its way round its folder. A
specialist has no shell, so it lists and searches with these. They see the
folder they are given and nothing outside it."""

import os
import re

from claude_agent_sdk import create_sdk_mcp_server, tool

FOLDER = {"type": "string", "description": "A folder inside your working folder. Leave out for all of it."}
NAMES = ("mcp__files__list_files", "mcp__files__search_files")  # as Claude names them
MOST_FILES = 1000
MOST_LINES = 200
LONGEST_LINE = 300


class Refused(Exception):
    pass


class Folder:
    def __init__(self, root):
        self.root = os.path.realpath(root)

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


def server(root):
    folder = Folder(root)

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

    return create_sdk_mcp_server("files", tools=[list_files, search_files])
