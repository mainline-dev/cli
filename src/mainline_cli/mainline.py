"""Mainline, through the MCP tools any coding agent would use: claiming the
next story handed to an agent, starting it, and reading its feature file.

Mainline has no tool yet that writes to a story's history or flags a story,
so what the runner would record there it says instead, and whether a
scenario is done comes from trunk's log. These go through record(), flag()
and scenario_landed(), so when Mainline has the tools only these change."""

import asyncio
import json

from mcp.client.client import Client

UNRECORDED = "Mainline can't record this yet:"


class MainlineRefused(Exception):
    pass


class Mainline:
    def __init__(self, connect, say, landed=None, stashed=None, detail=None):
        self.connect = connect
        self.say = say
        self.detail = detail or say
        self.landed = landed or (lambda message: False)
        self.stashed = stashed or (lambda message: False)

    def scenario_landed(self, story, scenario_name):
        """Whether the scenario is already done. Mainline has no per-scenario
        done flag a coding agent can read yet, so trunk's log answers: a
        commit named for the scenario."""
        return self.landed(f"[{story['id'][:8].upper()}] {scenario_name}")

    def claim(self, remote):
        try:
            answer = json.loads(self._call("claim_next_story", {"remote": remote}))
        except MainlineRefused as refused:
            self.say(_message(str(refused)))
            return None
        story = answer.get("story")
        if not story:
            self.say(answer.get("message", "No story is waiting for a coding agent."))
            return None
        try:
            self._call("start_story", {"story_id": story["id"]})
        except MainlineRefused as refused:
            self.say(_message(str(refused)))
            return None
        return story

    def can_claim(self):
        """Whether this sign-in is offered the tool that claims a story, which
        Mainline offers only for teams that allow coding agents to write."""
        names = asyncio.run(self._tool_names())
        if "claim_next_story" not in names:
            self.say("This sign-in can't claim stories. In Mainline, a team owner has to allow coding agents to "
                     "write, then sign in again with `mainline login`.")
            return False
        return True

    async def _tool_names(self):
        async with Client(self.connect()) as client:
            return {tool.name for tool in (await client.list_tools()).tools}

    def story(self, story_id):
        """A story by its ID, for picking up one claimed before."""
        story = json.loads(self._call("get_story", {"story_id": story_id}))
        return {"id": story["id"], "title": story["title"]}

    def scenario_stashed(self, story, scenario_name):
        """Whether a stopped run left the scenario's work stashed. Until
        Mainline's history says, the stash names answer."""
        return self.stashed(f"mainline: {story['id'][:8].upper()} / {scenario_name}")

    def feature_file(self, story_id):
        return self._call("get_feature_file", {"story_id": story_id})

    def record(self, story_id, what, details):
        self.detail(f"{UNRECORDED} {what} {json.dumps(details)}")

    def flag(self, story_id, reason):
        self.say(f"{UNRECORDED} flag {json.dumps(reason)}")

    def _call(self, tool, arguments):
        return asyncio.run(self._call_async(tool, arguments))

    async def _call_async(self, tool, arguments):
        async with Client(self.connect()) as client:
            result = await client.call_tool(tool, arguments)
        text = "".join(getattr(block, "text", "") for block in result.content)
        if result.is_error:
            raise MainlineRefused(text)
        return text


def _message(text):
    """Mainline's own words for a refusal, from the JSON it answers with."""
    try:
        return json.loads(text).get("message", text)
    except (ValueError, AttributeError):
        return text
