"""The model providers a specialist can run on, each reached over plain HTTPS
with no SDK and no coding agent's program between.

A provider is one of two formats. Anthropic has its own, which DeepSeek's
platform speaks too. OpenAI's Responses format is also OpenRouter's, which
reaches every other family of model. A
format turns a question and some tools into requests, and each answer into a
Turn, and keeps the conversation: every turn is sent back as it was given,
with what the model was thinking left sealed inside it."""

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

MOST_OUTPUT = 32_000
LONGEST_WAIT = 600
BUSY = (408, 409, 429, 500, 502, 503, 504, 529)
WAITS = (2, 8, 20)
LONGEST_ERROR = 400
# US dollars for a million tokens: in, out, read from the cache, written to
# it. Anthropic doesn't say what a run cost, so its runs are worked out here.
# A model not listed has its tokens counted and no cost given.
CLAUDE_PRICES = {
    "claude-fable-5-2": (8.0, 40.0, 0.2, 10.0),
    "claude-opus-5-5": (4.0, 20.0, 0.2, 5.0),
    "claude-sonnet-5-5": (2.0, 10.0, 0.1, 2.5),
}


class ProviderError(Exception):
    pass


@dataclass(frozen=True)
class Call:
    id: str
    tool: str
    asked: object  # a dict, or None when what the model wrote can't be read


@dataclass(frozen=True)
class Turn:
    model: str
    said: str
    calls: tuple
    tokens: tuple  # in and out
    cost_usd: float | None
    cut_short: str | None  # why the model stopped before it was done


def post(url, headers, body):
    """The provider's status and its answer, read as JSON."""
    if urllib.parse.urlparse(url).scheme not in ("http", "https"):
        raise ValueError(f"unsupported URL scheme: {url}")
    request = urllib.request.Request(url, json.dumps(body).encode(), {"content-type": "application/json", **headers})
    try:
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        with urllib.request.urlopen(request, timeout=LONGEST_WAIT) as answer:
            return answer.status, json.loads(answer.read())
    except urllib.error.HTTPError as error:
        said = error.read().decode(errors="replace")
        try:
            return error.code, json.loads(said)
        except ValueError:
            return error.code, {"error": {"message": said}}
    except (OSError, ValueError) as error:
        return 503, {"error": {"message": f"no answer: {error}"}}


class Conversation:
    def __init__(self, provider, key, model, instructions, tools, send=post, sleep=time.sleep):
        self.provider, self.key, self.model = provider, key, model
        self.instructions, self.tools = instructions, tools
        self.send, self.sleep = send, sleep
        self.so_far = []

    def ask(self, question):
        self.so_far.append({"role": "user", "content": question})
        return self._turn()

    def _answer(self, body):
        for wait in (*WAITS, None):
            status, answer = self.send(self.provider.url, self.headers(), body)
            failed = status != 200 or not isinstance(answer, dict) or answer.get("error")
            if not failed:
                return answer
            if status not in BUSY or wait is None:
                raise ProviderError(f"{self.provider.name} said {status}: {self._why(answer)}")
            self.sleep(wait)

    def _why(self, answer):
        error = answer.get("error") if isinstance(answer, dict) else None
        why = error.get("message") if isinstance(error, dict) else error
        return str(why or "nothing more").replace(self.key, "your key")[:LONGEST_ERROR]


class Messages(Conversation):
    """Anthropic's own format, which DeepSeek's platform speaks too."""

    def headers(self):
        return {"x-api-key": self.key, "anthropic-version": "2023-06-01"}

    def tell(self, results):
        """Each call's answer, as (the call, what it is told, whether it was refused)."""
        self.so_far.append(
            {
                "role": "user",
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": call.id,
                        "content": told,
                        **({"is_error": True} if refused else {}),
                    }
                    for call, told, refused in results
                ],
            }
        )
        return self._turn()

    def _turn(self):
        answer = self._answer(
            {
                "model": self.model,
                "max_tokens": MOST_OUTPUT,
                "system": self.instructions,
                "messages": self.so_far,
                "tools": [
                    {
                        "name": each["name"],
                        "description": each["description"],
                        "input_schema": each["takes"],
                        **({"strict": True} if self.provider.strict_tools else {}),
                    }
                    for each in self.tools
                ],
                **self.provider.asks(self.model),
            }
        )
        content, stop = answer["content"], answer.get("stop_reason")
        self.so_far.append({"role": "assistant", "content": content})
        use = answer.get("usage") or {}
        read, written = (use.get(f"cache_{each}_input_tokens") or 0 for each in ("read", "creation"))
        fresh, out = use.get("input_tokens") or 0, use.get("output_tokens") or 0
        model = answer.get("model") or self.model
        prices = CLAUDE_PRICES.get(model)
        cost = prices and sum(n * price for n, price in zip((fresh, out, read, written), prices)) / 1_000_000
        return Turn(
            model=model,
            tokens=(fresh + read + written, out),
            cost_usd=cost,
            said="\n".join(block["text"] for block in content if block["type"] == "text").strip(),
            calls=tuple(
                Call(block["id"], block["name"], block["input"]) for block in content if block["type"] == "tool_use"
            ),
            cut_short=None if stop in ("tool_use", "end_turn") else str(stop),
        )


class Responses(Conversation):
    """OpenAI's format, which OpenRouter speaks too."""

    def headers(self):
        return {"authorization": f"Bearer {self.key}"}

    def tell(self, results):
        self.so_far += [
            {"type": "function_call_output", "call_id": call.id, "output": told} for call, told, _ in results
        ]
        return self._turn()

    def _turn(self):
        answer = self._answer(
            {
                "model": self.model,
                "max_output_tokens": MOST_OUTPUT,
                "instructions": self.instructions,
                "input": self.so_far,
                "store": False,
                "include": ["reasoning.encrypted_content"],
                "tools": [
                    {
                        "type": "function",
                        "name": each["name"],
                        "description": each["description"],
                        "strict": True,
                        "parameters": each["takes"],
                    }
                    for each in self.tools
                ],
                **self.provider.asks(self.model),
            }
        )
        output = answer.get("output") or []
        self.so_far += output
        use = answer.get("usage") or {}
        cut_short = None
        if answer.get("status") != "completed":
            cut_short = (answer.get("incomplete_details") or {}).get("reason") or str(answer.get("status"))
        return Turn(
            model=answer.get("model") or self.model,
            cost_usd=use.get("cost"),
            cut_short=cut_short,
            tokens=(use.get("input_tokens") or 0, use.get("output_tokens") or 0),
            said="\n".join(
                part["text"]
                for item in output
                if item["type"] == "message"
                for part in item["content"]
                if part.get("type") == "output_text"
            ).strip(),
            calls=tuple(
                Call(item["call_id"], item["name"], _read(item["arguments"]))
                for item in output
                if item["type"] == "function_call"
            ),
        )


def _read(arguments):
    try:
        asked = json.loads(arguments or "{}")
    except ValueError:
        return None
    return asked if isinstance(asked, dict) else None


def _nothing_more(model):
    return {}


def _keeps_a_cache(model):
    return {"cache_control": {"type": "ephemeral"}}


def _openrouter_asks(model):
    """No code goes to a host that keeps it or trains on it. Claude keeps a
    cache only when it is asked to."""
    return {
        "provider": {"data_collection": "deny"},
        **(_keeps_a_cache(model) if model.startswith("anthropic/") else {}),
    }


@dataclass(frozen=True)
class Provider:
    name: str
    url: str
    key: str  # the environment variable its API key is read from
    speaks: type
    asks: object = _nothing_more  # what only this provider is asked
    strict_tools: bool = True  # whether it can hold a model to a tool's schema


PROVIDERS = {
    "openai": Provider("OpenAI", "https://api.openai.com/v1/responses", "OPENAI_API_KEY", Responses),
    "anthropic": Provider(
        "Anthropic", "https://api.anthropic.com/v1/messages", "ANTHROPIC_API_KEY", Messages, _keeps_a_cache
    ),
    # It caches on its own, and its docs name no strict tools in this format.
    "deepseek": Provider(
        "DeepSeek",
        "https://api.deepseek.com/anthropic/v1/messages",
        "DEEPSEEK_API_KEY",
        Messages,
        strict_tools=False,
    ),
    "openrouter": Provider(
        "OpenRouter", "https://openrouter.ai/api/v1/responses", "OPENROUTER_API_KEY", Responses, _openrouter_asks
    ),
}
