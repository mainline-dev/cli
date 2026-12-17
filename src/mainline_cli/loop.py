"""A specialist at work: one question to a model, then its tool calls, one
turn after another, until it is done. It is the same on every provider.

The guard is asked about every call before anything is touched. The tools are
the five here and, for a specialist whose answer has a form, one to hand it
in."""

from mainline_cli import files
from mainline_cli.guards import ToolGuard
from mainline_cli.providers import ProviderError

MOST_TURNS = 150
HANDS_IN = "hand_in"
NOT_HANDED_IN = f"Hand your answer in with {HANDS_IN}. It is not taken any other way."


def _object(**properties):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


_TEXT = {"type": "string"}
_PATH = {"type": "string", "description": "A path from your working folder."}
_FOLDER = {"type": "string", "description": "A folder inside your working folder, or . for all of it."}
READ = {
    "list_files": ("List the files in your working folder, or in one folder inside it.", _object(folder=_FOLDER)),
    "search_files": (
        "Find the lines in your working folder's files that match a regular expression.",
        _object(pattern=_TEXT, folder=_FOLDER),
    ),
    "Read": (
        f"Read a file, with its line numbers. A long one comes {files.MOST_READ} lines at a time.",
        _object(file_path=_PATH, from_line={"type": "integer", "description": "1 for the start."}),
    ),
}
WRITE = {
    "Write": ("Write a new file, or replace a whole one.", _object(file_path=_PATH, content=_TEXT)),
    "Edit": (
        "Replace text in a file. The old text must be in it exactly once.",
        _object(file_path=_PATH, old_string=_TEXT, new_string=_TEXT),
    ),
}


class Agent:
    def __init__(self, role, layout, instructions, converse, say, may_write, form=None):
        """`converse` starts a conversation, given the instructions and the
        tools. `form` is the schema of the answer, when it has one."""
        self.role, self.say, self.converse, self.instructions = role, say, converse, instructions
        self.form = form
        self.folder = files.Folder(layout.root)
        self.tools = {
            **READ,
            **(WRITE if may_write else {}),
            **({HANDS_IN: ("Hand in your answer, once, when you are done.", _strict(form))} if form else {}),
        }
        self.guard = ToolGuard(role, layout, only=set(self.tools), record=self._refused)
        self.said, self.outcome, self.handed_in = "", None, None
        self.model, self.cost_usd, self.tokens = None, 0.0, (0, 0)

    def ask(self, question):
        conversation = self.converse(
            self.instructions,
            [{"name": name, "description": about, "takes": takes} for name, (about, takes) in self.tools.items()],
        )
        try:
            self.outcome = self._work(conversation, question)
        except ProviderError as error:
            self.outcome = f"stopped: {error}"
        if self.outcome != "finished":
            self.say(f"  {self.role} {self.outcome}")

    def _work(self, conversation, question):
        turn, reminded = self._heard(conversation.ask(question)), False
        for _ in range(MOST_TURNS):
            if turn.cut_short:
                return f"stopped: the model was cut short ({turn.cut_short})"
            if turn.calls:
                results = [(call, *self._do(call)) for call in turn.calls]
                if self.handed_in is not None:
                    return "finished"
                turn = self._heard(conversation.tell(results))
            elif self.form and not reminded:
                turn, reminded = self._heard(conversation.ask(NOT_HANDED_IN)), True
            else:
                return "stopped: no answer was handed in" if self.form else "finished"
        return f"stopped: not done after {MOST_TURNS} turns"

    def _heard(self, turn):
        self.model = turn.model
        self.tokens = tuple(before + now for before, now in zip(self.tokens, turn.tokens))
        # One turn with no cost leaves the whole run's unknown.
        known = self.cost_usd is not None and turn.cost_usd is not None
        self.cost_usd = self.cost_usd + turn.cost_usd if known else None
        if turn.said:
            self.said = turn.said
            self.say(f"  {self.role}: {turn.said}")
        return turn

    def _do(self, call):
        """What the call is told, and whether it was refused."""
        asked = call.asked
        self.say(f"  {self.role} uses {call.tool} {self.guard.about(call.tool, asked or {})}".rstrip())
        if asked is None:
            return "That call could not be read as JSON. Make it again.", True
        why = self.guard.check(call.tool, asked)
        if why is not None:
            return why, True
        try:
            return self._use(call.tool, asked), False
        except files.Refused as refused:
            return str(refused), True
        except (KeyError, TypeError) as error:
            return f"That call to {call.tool} was not well formed: {error}.", True

    def _use(self, tool, asked):
        if tool == HANDS_IN:
            self.handed_in = asked
            return "Handed in."
        if tool == "list_files":
            return self.folder.listing(asked.get("folder") or ".")
        if tool == "search_files":
            return self.folder.search(asked["pattern"], asked.get("folder") or ".")
        if tool == "Read":
            return self.folder.read(asked["file_path"], asked.get("from_line") or 1)
        if tool == "Write":
            return self.folder.write(asked["file_path"], asked["content"])
        return self.folder.edit(asked["file_path"], asked["old_string"], asked["new_string"])

    def _refused(self, what, details):
        self.say(
            f"  {self.role} was {what}: " + " ".join(str(value) for key, value in details.items() if key != "role")
        )


def _strict(schema):
    """The form with nothing allowed beside what it names, at every level:
    the providers hold a model to a form only then."""
    if schema.get("type") == "object":
        return {
            **schema,
            "additionalProperties": False,
            "properties": {name: _strict(each) for name, each in schema["properties"].items()},
        }
    return {**schema, "items": _strict(schema["items"])} if schema.get("type") == "array" else schema
