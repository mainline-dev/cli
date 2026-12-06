"""Mainline, through the MCP tools any coding agent would use: claiming the
next story handed to an agent, starting it, and reading its feature file.

Mainline has no tool yet that writes to a story's history or flags a story,
so what the runner would record there it says instead. Both go through
record() and flag(), so when Mainline has the tools only these change."""

import asyncio
import json

from mcp.client.client import Client

UNRECORDED = "Mainline can't record this yet:"


class MainlineRefused(Exception):
    pass


class Mainline:
    def __init__(self, connect, say):
        self.connect = connect
        self.say = say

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

    def feature_file(self, story_id):
        return self._call("get_feature_file", {"story_id": story_id})

    def record(self, story_id, what, details):
        self.say(f"{UNRECORDED} {what} {json.dumps(details)}")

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
