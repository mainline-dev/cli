"""What each agent may touch. The tester reads and searches only the tests
and feature files, and writes only tests, so it writes steps from the
scenario rather than from the code; its shell runs only the repository's own
scenario and suite commands. The builder may not change feature files
or step definitions, so it can't make a scenario pass by changing it. Every
path is resolved against the repository first, so ../ can't get round either
rule, and a shell command is checked for the paths it names. Each refusal is
recorded.

A specialist, of any role, is kept to its job instead: it reads its own folder
and changes only the paths the job lets it edit."""

import os
import re
import shlex
from dataclasses import dataclass

from claude_agent_sdk import PermissionResultAllow, PermissionResultDeny

from mainline_cli import files

READS = {"Read": "file_path", "NotebookRead": "notebook_path"}
WRITES = {"Write": "file_path", "Edit": "file_path", "MultiEdit": "file_path", "NotebookEdit": "notebook_path",
          files.EDIT: "path"}
SEARCHES = {"Grep", "Glob"}
# A subagent's own tool calls might not come back through this guard.
NEVER = {"Task", "Agent"}
GLOB_CHARS = re.compile(r"[*?\[{]")
SHELL_JOINS = re.compile(r"[;&|<>`\n]|\$\(")


@dataclass(frozen=True)
class Layout:
    root: str
    features: str = ".mainline/features"
    steps: str | tuple = "features/step_definitions"
    tests: tuple = ("features", "test", "tests", "spec")
    # A specialist's root is its own folder, which holds only what it may read.
    # These are the paths in it that its job lets it edit. None for the runner.
    may_edit: tuple | None = None

    @classmethod
    def default(cls, root):
        return cls(root=os.path.normpath(root))

    def relative(self, path):
        """The path within the repository, or None for one outside it. Both
        are resolved first, so a root reached through a link (macOS keeps
        its temporary folders behind one) and a full path to the same file
        agree, and a link inside the root that points out of it is outside."""
        root = os.path.realpath(self.root)
        full = os.path.realpath(path if os.path.isabs(path) else os.path.join(root, path))
        if full != root and not full.startswith(root + os.sep):
            return None
        return os.path.relpath(full, root)

    def is_feature(self, rel):
        return rel.endswith(".feature")

    def is_steps(self, rel):
        folders = (self.steps,) if isinstance(self.steps, str) else self.steps
        return any(_within(rel, folder) for folder in folders)

    def is_test(self, rel):
        return _within(rel, self.features) or any(_within(rel, folder) for folder in self.tests)

    def is_editable(self, rel):
        return any(_within(rel, os.path.normpath(path)) for path in self.may_edit)


def _within(rel, folder):
    return rel == folder or rel.startswith(folder + "/")


def _search_base(tool_name, tool_input):
    base = tool_input.get("path") or "."
    if tool_name == "Glob":
        literal = []
        for part in (tool_input.get("pattern") or "").split("/"):
            if GLOB_CHARS.search(part):
                break
            literal.append(part)
        base = os.path.join(base, *literal) if literal else base
    return base


def _paths_in(command):
    try:
        tokens = shlex.split(command)
    except ValueError:
        tokens = command.split()
    return [t for t in tokens if not t.startswith("-") and ("/" in t or re.search(r"\.\w+$", t))]


class ToolGuard:
    def __init__(self, role, layout, record, commands=None, only=None):
        self.commands = commands or {}
        self.only = only  # every tool this agent may use at all, or None for no such limit
        self.role = role
        self.layout = layout
        self.record = record

    async def can_use_tool(self, tool_name, tool_input, context):
        why = self.refusal(tool_name, tool_input)
        if why is None:
            return PermissionResultAllow(updated_input=tool_input)
        self.record("refused", {"role": self.role, "tool": tool_name, **self._target(tool_name, tool_input)})
        return PermissionResultDeny(message=why)

    def _own_command(self, command):
        """One of the repository's own scenario or suite commands, as its
        .mainline.toml gives them, with nothing chained on or redirected."""
        if SHELL_JOINS.search(command):
            return False
        for template in self.commands.values():
            fixed = template.split("{", 1)[0].strip()
            if fixed and (command.strip() == fixed or command.strip().startswith(fixed + " ")):
                return True
        return False

    def _target(self, tool_name, tool_input):
        if tool_name == "Bash":
            return {"command": tool_input.get("command", "")}
        key = READS.get(tool_name) or WRITES.get(tool_name)
        if key:
            return {"path": tool_input.get(key, "")}
        if tool_name in SEARCHES:
            return {"path": tool_input.get("path") or tool_input.get("pattern") or "."}
        return {}

    def refusal(self, tool_name, tool_input):
        if self.only is not None and tool_name not in self.only:
            return f"The {self.role} reads and writes files, and lists and searches them with its own tools. " \
                   "It has nothing else."
        if self.layout.may_edit is not None:
            return self._specialist(tool_name, tool_input)
        if tool_name in NEVER:
            return f"The {self.role} works alone, without subagents."
        if tool_name == "Bash" and self._own_command(tool_input.get("command", "")):
            return None
        if self.role == "tester":
            return self._tester(tool_name, tool_input)
        return self._builder(tool_name, tool_input)

    def _specialist(self, tool_name, tool_input):
        layout = self.layout
        if tool_name in READS and layout.relative(tool_input.get(READS[tool_name], "")) is None:
            return f"The {self.role} reads only its own folder."
        if tool_name in WRITES:
            rel = layout.relative(tool_input.get(WRITES[tool_name], ""))
            if rel is None or layout.is_feature(rel) or not layout.is_editable(rel):
                return f"The {self.role} may change only: {', '.join(layout.may_edit)}. Feature files never change."
            if tool_name != files.EDIT and rel in map(os.path.normpath, files.single(layout.root, layout.may_edit)):
                return f"Change {rel} with your edit_file tool: only the file itself can be written, not its folder."
        return None

    def _tester(self, tool_name, tool_input):
        layout = self.layout
        only_tests = "The tester reads only the tests and feature files, and writes only tests."
        if tool_name in READS:
            rel = layout.relative(tool_input.get(READS[tool_name], ""))
            return None if rel is not None and layout.is_test(rel) else only_tests
        if tool_name in SEARCHES:
            rel = layout.relative(_search_base(tool_name, tool_input))
            return None if rel is not None and layout.is_test(rel) else only_tests
        if tool_name in WRITES:
            rel = layout.relative(tool_input.get(WRITES[tool_name], ""))
            if rel is None or not layout.is_test(rel) or layout.is_feature(rel):
                return "The tester writes steps and tests, never feature files or code."
            return None
        if tool_name == "Bash":
            return "The tester's shell runs only the repository's scenario and suite commands. " \
                   "Read, search and list files with Read, Grep and Glob, under the tests and feature files."
        return None

    def _builder(self, tool_name, tool_input):
        layout = self.layout
        no_tests = "The builder may not change feature files or step definitions."
        if tool_name in WRITES:
            rel = layout.relative(tool_input.get(WRITES[tool_name], ""))
            if rel is None:
                return "The builder works inside the repository."
            return no_tests if layout.is_feature(rel) or layout.is_steps(rel) else None
        if tool_name == "Bash":
            for path in _paths_in(tool_input.get("command", "")):
                rel = layout.relative(path)
                if rel is not None and (layout.is_feature(rel) or layout.is_steps(rel)):
                    return no_tests
        return None
