"""The tester and the builder, each a Claude agent run through the Agent SDK
in the repository, on one scenario at a time.

Each is kept to its own files twice over. A PreToolUse hook asks the guard
about every tool call, including reads and searches that Claude Code allows
without asking, and the permission callback asks it again for calls that do
ask. The API key is never passed in: the SDK reads ANTHROPIC_API_KEY from the
environment it inherits."""

import asyncio

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    HookMatcher,
    ResultMessage,
    TextBlock,
    ToolUseBlock,
)

from mainline_cli import files
from mainline_cli.guards import ToolGuard

TESTER = """You are the tester. Write the step definitions and any test code this one scenario needs, from the \
scenario's words alone. You cannot read the application's source, only the tests and feature files: read, search \
and list them with Read, Grep and Glob, giving paths from the repository root. Your shell runs only `{scenario}` and \
`{suite}`, each on its own. Do not change \
the feature file: it comes from Mainline. When you are done, run the scenario with `{scenario}` and check it fails \
because the behaviour is missing, never because of a typo, a missing require or broken setup. Do not write \
application code and do not commit."""

# The tester run by mainline-specialist. It works in a folder without the
# application, so it is told to run nothing: its test is run for it afterwards.
BLIND_TESTER = """You are the tester. Write the test this one scenario needs, from the scenario's words alone. \
Write one test for this scenario. Do not change or remove existing tests.

You are working in a folder that holds the test code you may read. The application's code is not here, and you \
do not need it.

Do not run anything. When you finish, your test is run in the repository. It must fail because the behaviour is \
missing, and for no other reason: a typo, a missing require or broken setup does not count.

If the test needs something the test code does not offer yet, add it by name in the files you may edit, and leave \
what is behind it to the builder. What you add must fail with a clear 'not built yet' when called.

If the scenario can't be tested from what is here, say why and write nothing.

Do not change the feature file: it comes from Mainline. Do not write application code."""

# The builder run by mainline-specialist. Its folder is the checkout, with the
# acceptance tests read-only and the unit tests its own. It has no shell, so
# the suite is run for it afterwards.
SPECIALIST_BUILDER = """You are the builder. Make this one scenario pass with the smallest change to the application.

You are working in a checkout of the repository. The scenario's test is already written, and it fails because the \
behaviour is missing. Find it and read it first, then read how the code near your change does the same kind of thing, \
and follow that.

The scenario's test, the other acceptance tests and the language they are written in are locked: you can read them \
and not change them. If the test calls something that says 'not built yet', build what is behind it in the files you \
may edit.

The unit tests in the files you may edit are yours. Work in two loops. The scenario's test is the outer one. Inside \
it, take one small piece of behaviour at a time: first write a unit test for it, beside the unit tests for the code \
around it and in their style, then write the code that test asks for and no more. Test what the code does, never how \
it does it. Cover each way a condition you add can go. Wiring that only connects the test to the application needs no \
unit test. Change an existing unit test only when this scenario makes what it says untrue, and say which and why. If \
you may edit no unit tests, say so.

Do not run anything. When you finish, the whole test suite is run in the repository. The scenario's test and every \
other test must pass.

Build only what this scenario needs. If it can't pass without changing a test or a file you may not edit, say which \
and why, and change nothing.

Do not commit."""

CHANGED_TESTS = {"type": "json_schema", "schema": {
    "type": "object",
    "properties": {"changed_tests": {
        "description": "Every existing test you added lines to, and why the scenario needed it",
        "type": "array",
        "items": {"type": "object", "properties": {
            "file": {"type": "string"}, "test": {"type": "string"}, "reason": {"type": "string"}},
            "required": ["file", "test", "reason"]},
    }},
    "required": ["changed_tests"],
}}

BUILDER = """You are the builder. Make this one scenario pass with the smallest change to the application. You may \
not change feature files or step definitions: they are the tester's. Run the scenario with `{scenario}` and the full \
suite with `{suite}`, and keep going until both pass. Do not commit: the runner commits once both pass."""


# The only built-in tools a specialist is started with. It has no shell.
FILE_TOOLS = ("Read", "Write", "Edit")
READ_TOOLS = ("Read",)
# How Claude Code hands in an answer that has a form.
HANDS_IN = "StructuredOutput"


class ClaudeAgent:
    def __init__(self, role, layout, model, commands, record, say, client=None, prompt=None, tools=None, form=None):
        """A specialist is given its built-in tools, and has its own for
        finding its way round. The runner's agents have Claude Code's."""
        self.role = role
        self.prompt = prompt
        self.tools = tools
        self.form = form or (CHANGED_TESTS if role == "tester" and not tools else None)
        self.said, self.outcome = "", None  # the last run's closing words, and how it ended
        self.handed_in = {}  # the last run's answer, when it has a form
        self.layout = layout
        self.model = model
        self.commands = commands
        self.say = say
        self.record = record
        self.story_id = None
        # The files a specialist's job names one by one.
        self.alone = files.single(layout.root, layout.may_edit) if tools else ()
        self.guard = ToolGuard(role, layout, lambda what, details: self.record(self.story_id, what, details),
                               commands=commands,
                               only={*tools, *files.NAMES, *([files.EDIT] if self.alone else []),
                                     *([HANDS_IN] if form else [])} if tools else None)
        self.client = client or ClaudeSDKClient

    def work_on(self, story, scenario, feature, brief=None):
        return self.ask(story, self._prompt(story, scenario, feature) + _brief(brief))

    def ask(self, story, question):
        self.story_id = story["id"]
        return asyncio.run(self._work(question))

    def options(self):
        role_prompt = self.prompt or (TESTER if self.role == "tester" else BUILDER).format(**self.commands)
        return ClaudeAgentOptions(
            model=self.model,
            cwd=self.layout.root,
            system_prompt={"type": "preset", "preset": "claude_code", "append": role_prompt},
            permission_mode="default",
            can_use_tool=self.guard.can_use_tool,
            hooks={"PreToolUse": [HookMatcher(matcher=None, hooks=[self._hook])]},
            # A specialist takes nothing from the checkout: its settings can hold hooks, which run commands.
            setting_sources=[] if self.tools else ["project"],
            mcp_servers={"files": files.server(self.layout.root, self.alone)} if self.tools else {},
            tools=list(self.tools) if self.tools else None,
            output_format=self.form,
        )

    async def _hook(self, hook_input, tool_use_id, context):
        decision = await self.guard.can_use_tool(hook_input["tool_name"], hook_input["tool_input"], context)
        if getattr(decision, "behavior", "allow") == "deny":
            return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                           "permissionDecisionReason": decision.message}}
        return {}

    async def _work(self, question):
        model, cost, handed_in, said, outcome = self.model, 0.0, {}, "", "finished"
        async with self.client(options=self.options()) as claude:
            await claude.query(question)
            async for message in claude.receive_response():
                if isinstance(message, AssistantMessage):
                    model = message.model or model
                    for block in message.content:
                        if isinstance(block, TextBlock) and block.text.strip():
                            said = block.text.strip()
                            self.say(f"  {self.role}: {said}")
                        elif isinstance(block, ToolUseBlock):
                            target = " ".join(str(value) for value in self.guard._target(block.name, block.input).values())
                            self.say(f"  {self.role} uses {block.name} {target}".rstrip())
                elif isinstance(message, ResultMessage):
                    cost = message.total_cost_usd or 0.0
                    said = said or (message.result or "").strip()
                    if isinstance(message.structured_output, dict):
                        handed_in = message.structured_output
                    if message.is_error:
                        outcome = f"stopped: {message.subtype}"
                        self.say(f"  {self.role} stopped: {message.subtype}")
        self.said, self.outcome, self.handed_in = said, outcome, handed_in
        ran = {"model": model, "cost_usd": cost}
        return {**ran, "changed_tests": handed_in.get("changed_tests", [])} if self.role == "tester" else ran

    def _prompt(self, story, scenario, feature):
        whole = f"The whole feature file, from Mainline:\n\n{feature}\n\n" if feature else ""
        return f"Story: {story['title']}\n\n{whole}Work on this scenario only:\n\n{scenario.text}\n"


def _brief(brief):
    """What the repository tells the tester: where the test goes, how it is
    named, what it may edit, and the steps its test DSL already has."""
    if not brief:
        return ""
    lines = ["", "How this repository's tests work:"]
    lines += [f"- {play}" for play in brief.get("plays", [])]
    if brief.get("acceptance"):
        lines.append(f"- Put the scenario's test in {brief['acceptance']}.")
    if brief.get("naming"):
        lines.append(f"- {brief['naming']}")
    if brief.get("tester_may_edit"):
        lines.append(f"- You may edit only: {', '.join(brief['tester_may_edit'])}.")
    if not brief.get("existing_tests_stay"):
        lines.append("- An existing test may only gain lines. Removing or changing a line in one stops the run.")
    if brief.get("dsl_steps"):
        lines.append("- The test DSL's steps. Use these before writing new ones:")
        lines += [f"    {step}" for step in brief["dsl_steps"]]
    if brief.get("note"):
        lines += ["", "A note for this run:", "", brief["note"].strip()]
    return "\n".join(lines) + "\n"
