"""A stand-in for the model providers a specialist runs on. It speaks each provider's own format and is as strict as the real one:
it wants the right key in the right place, every turn sent back as it gave it,
and an answer to each tool call it made."""

import json

MESSAGES = {
    "https://api.anthropic.com/v1/messages": "anthropic",
    "https://api.deepseek.com/anthropic/v1/messages": "deepseek",
}
RESPONSES = {"https://api.openai.com/v1/responses": "openai", "https://openrouter.ai/api/v1/responses": "openrouter"}
KEYS = {
    "anthropic": "ANTHROPIC_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
    "openai": "OPENAI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
}


class StandIn:
    """Plays a script of tool calls, one a turn, then closes with words."""

    def __init__(self):
        self.script = []
        self.hands_in = None  # its answer, when it has a form and hands it in
        self.closing = "Done."
        self.serves = None  # the model it says it ran, when not the one asked for
        self.requests = []  # (provider, body)
        self.answers = []  # what each tool call was answered with
        self.marked_refused = []  # whether each answer was marked as a refusal, where the format can say so
        self.reminded = None  # a turn after which it hands in only once it is reminded
        self.usage = {"input_tokens": 1000, "output_tokens": 100}
        self.first = []  # the statuses it answers with before it starts
        self.cut_short = False
        self._sent = []

    def post(self, url, headers, body):
        headers = {name.lower(): value for name, value in headers.items()}
        body = json.loads(json.dumps(body))
        messages = url in MESSAGES
        provider = MESSAGES[url] if messages else RESPONSES[url]
        held = headers.get("x-api-key") if messages else headers.get("authorization")
        wanted = f"key-for-{provider}" if messages else f"Bearer key-for-{provider}"
        if held != wanted:
            return 401, {"error": {"message": f"wrong key: {held.removeprefix('Bearer ')}"}}
        if self.first:
            return self.first.pop(0), {"error": {"message": "try later"}}
        if provider == "deepseek":
            _only_what_deepseek_documents(body)
        elif not self.requests:
            _all_strict(body["tools"])
        if not self.requests and self.hands_in is not None and self.reminded is None:
            self.script.append(("hand_in", self.hands_in))
        self.requests.append((provider, body))
        turn = len(self.requests) - 1
        return 200, (self._messages if messages else self._responses)(body, turn)

    def _messages(self, body, turn):
        if self.reminded is not None and turn == self.reminded + 1:
            self.answers.append(body["messages"][-1]["content"])
            self.script += [None] * (turn - len(self.script)) + [("hand_in", self.hands_in)]
        elif 0 < turn <= len(self.script):
            *_, said, told = body["messages"]
            assert said == {"role": "assistant", "content": self._sent[-1]}, "the turn was not sent back as given"
            assert [each["tool_use_id"] for each in told["content"]] == [f"call{turn - 1}"]
            self.answers.append(told["content"][0]["content"])
            self.marked_refused.append(told["content"][0].get("is_error", False))
        if turn < len(self.script):
            name, asked = self.script[turn]
            content, stop = (
                [
                    {"type": "thinking", "thinking": "", "signature": f"s{turn}"},
                    {"type": "tool_use", "id": f"call{turn}", "name": name, "input": asked},
                ],
                "tool_use",
            )
        else:
            content, stop = [{"type": "text", "text": self.closing}], "max_tokens" if self.cut_short else "end_turn"
        self._sent.append(content)
        return {"model": self.serves or body["model"], "content": content, "stop_reason": stop, "usage": self.usage}

    def _responses(self, body, turn):
        if 0 < turn <= len(self.script):
            told = body["input"][-1]
            assert body["input"][-1 - len(self._sent[-1]) : -1] == self._sent[-1], "the turn was not sent back as given"
            assert (told["type"], told["call_id"]) == ("function_call_output", f"call{turn - 1}")
            self.answers.append(told["output"])
        assert body["store"] is False, "the provider was asked to keep the conversation"
        if turn < len(self.script):
            name, asked = self.script[turn]
            output = [
                {"type": "reasoning", "id": f"r{turn}", "summary": [], "encrypted_content": "sealed"},
                {
                    "type": "function_call",
                    "call_id": f"call{turn}",
                    "name": name,
                    "arguments": asked if isinstance(asked, str) else json.dumps(asked),
                },
            ]
        else:
            output = [
                {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": self.closing}]}
            ]
        self._sent.append(output)
        return {
            "model": self.serves or body["model"],
            "output": output,
            **(
                {"status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"}}
                if self.cut_short
                else {"status": "completed"}
            ),
            "usage": self.usage,
        }

    def tools(self):
        """The names of the tools the model was given."""
        return sorted(tool["name"] for tool in self.requests[0][1]["tools"])

    def question(self):
        _, body = self.requests[0]
        return body.get("messages", body.get("input"))[0]["content"]

    def instructions(self):
        _, body = self.requests[0]
        return body.get("system", body.get("instructions"))


def _only_what_deepseek_documents(body):
    """Its docs name no strict tools and no cache to ask for: it caches on its own."""
    assert set(body) == {"model", "max_tokens", "system", "messages", "tools"}
    assert all(set(tool) == {"name", "description", "input_schema"} for tool in body["tools"])


def _all_strict(tools):
    """A provider holds a model to a tool's schema only when every object in
    it names all it holds and allows nothing more."""

    def strict(schema):
        if schema.get("type") == "object":
            assert schema.get("additionalProperties") is False, schema
            assert sorted(schema.get("required", [])) == sorted(schema["properties"]), schema
            return all(strict(each) for each in schema["properties"].values())
        return strict(schema["items"]) if schema.get("type") == "array" else True

    for tool in tools:
        assert strict(tool.get("input_schema") or tool.get("parameters")), tool["name"]
