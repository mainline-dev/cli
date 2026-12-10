"""Whether what a specialist quoted is where it says it is. Nothing a
specialist says of the code is kept unless the code is there."""

import os


def line_in_file(quote, path, folder):
    """The line of the file the quote starts on, or None for a quote that is
    not there, or a file outside the folder or unreadable."""
    return line_of(quote, _text_of(path, folder))


def line_of(quote, text):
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


def _text_of(path, folder):
    root = os.path.realpath(folder)
    full = os.path.realpath(os.path.join(root, path))
    if os.path.isabs(path) or not full.startswith(root + os.sep):
        return ""
    try:
        with open(full, encoding="utf-8") as file:
            return file.read()
    except (OSError, UnicodeDecodeError):
        return ""
