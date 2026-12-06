"""What a run shows: one line per event on screen, and everything, the
agents' full text included, in the run's log. With verbose, the details are
shown live too."""

import pathlib


class Output:
    def __init__(self, path, show=print, verbose=False):
        self.path = pathlib.Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.file = self.path.open("a")
        self.show = show
        self.verbose = verbose

    def event(self, line):
        self.show(line)
        self._write(line)

    def detail(self, line):
        if self.verbose:
            self.show(line)
        self._write(line)

    def _write(self, line):
        self.file.write(line + "\n")
        self.file.flush()

    def close(self):
        self.file.close()
