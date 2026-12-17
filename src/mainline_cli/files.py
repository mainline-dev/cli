"""A specialist's own file tools. It has no shell, so it finds its way round its
folder by listing and searching with these. They see the folder they are given
and nothing outside it. What it may change there is for the guard to say."""

import os
import re

MOST_FILES = 1000
MOST_LINES = 200
LONGEST_LINE = 300
MOST_READ = 2000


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
            found += [
                os.path.relpath(os.path.join(here, name), self.root)
                for name in names
                if self._inside(os.path.join(here, name))
            ]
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
                    found += [
                        f"{path}:{number}: {line.rstrip()[:LONGEST_LINE]}"
                        for number, line in enumerate(file, 1)
                        if wanted.search(line)
                    ]
            except (OSError, UnicodeDecodeError):
                continue
        return found

    def listing(self, folder="."):
        return _first(self.files(folder), MOST_FILES) or "There are no files here."

    def search(self, pattern, folder="."):
        return _first(self.matches(pattern, folder), MOST_LINES) or "Nothing matches."

    def read(self, path, start=1):
        lines = self._text(path).splitlines()
        start = max(start, 1)
        shown = [f"{number}\t{line}" for number, line in enumerate(lines[start - 1 : start - 1 + MOST_READ], start)]
        left = len(lines) - (start - 1 + len(shown))
        if left > 0:
            shown.append(f"... and {left} more lines. Read from line {start + len(shown)} to go on.")
        return "\n".join(shown) or f"{path} has nothing from line {start}."

    def write(self, path, content):
        real = self._within(path)
        try:
            os.makedirs(os.path.dirname(real), exist_ok=True)
            _put(real, content)
        except (OSError, UnicodeError) as error:
            raise Refused(f"{path} can't be written: {error}.") from error
        return f"Wrote {path}."

    def edit(self, path, old, new):
        """Changes the file where it is, keeping its line endings. Only the
        file itself need be writable, and not the folder it is in."""
        text = self._text(path)
        times = text.count(old) if old else 0
        if times != 1:
            raise Refused(f"The old text is in {path} {times} times. Give text that is there exactly once.")
        try:
            _put(self._within(path), text.replace(old, new))
        except (OSError, UnicodeError) as error:
            raise Refused(f"{path} can't be changed: {error}.") from error
        return f"Changed {path}."

    def _text(self, path):
        try:
            with open(self._within(path), encoding="utf-8", newline="") as file:
                return file.read()
        except (OSError, UnicodeError) as error:
            raise Refused(f"{path} can't be read: {error}.") from error

    def _within(self, path):
        real = self._inside(path)
        if real is None:
            raise Refused(f"'{path}' is outside your working folder.")
        return real

    def _inside(self, path):
        """The real path, or None for one outside the working folder."""
        real = os.path.realpath(os.path.join(self.root, path))
        return real if real == self.root or real.startswith(self.root + os.sep) else None


def _put(real, text):
    with open(real, "w", encoding="utf-8", newline="") as file:
        file.write(text)


def _first(lines, most):
    left_out = len(lines) - most
    if left_out > 0:
        lines = lines[:most] + [f"... and {left_out} more. Ask for one folder to see the rest."]
    return "\n".join(lines)
