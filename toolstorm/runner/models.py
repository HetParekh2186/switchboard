"""Model clients: Claude, record-and-replay, and a scripted reference agent."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Protocol

from toolstorm.tasks.spec import Task, resolve

Message = dict[str, Any]


@dataclass(frozen=True)
class Usage:
    input: int = 0
    output: int = 0
    cache_read: int = 0
    cache_write: int = 0

    @property
    def prompt(self) -> int:
        """Every token in the prompt, cached or not."""
        return self.input + self.cache_read + self.cache_write


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    args: dict[str, Any]


@dataclass(frozen=True)
class Reply:
    content: list[dict[str, Any]]
    """Raw content blocks, sent back unchanged on the next step."""
    stop_reason: str
    usage: Usage = field(default_factory=Usage)

    @property
    def tool_calls(self) -> list[ToolCall]:
        return [
            ToolCall(b["id"], b["name"], b["input"])
            for b in self.content
            if b["type"] == "tool_use"
        ]


@dataclass(frozen=True)
class Request:
    system: str
    tools: list[dict[str, Any]]
    messages: list[Message]
    seed: int = 0


class ModelClient(Protocol):
    name: str

    def complete(self, request: Request) -> Reply: ...


# USD per million tokens: input, output, cache read. Checked 2026-12-27.
# https://platform.claude.com/docs/en/about-claude/pricing
PRICES: dict[str, tuple[float, float, float]] = {
    "claude-opus-5-6": (4.00, 20.00, 0.20),
    "claude-sonnet-5-6": (2.00, 10.00, 0.10),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
}
CACHE_WRITE_FACTOR = 1.25
HAIKU_LONG_PROMPT, HAIKU_LONG_FACTOR = 100_000, 5


def cost_usd(model: str, usage: Usage) -> float:
    price_in, price_out, price_read = PRICES[model]
    total = (
        usage.input * price_in
        + usage.cache_write * price_in * CACHE_WRITE_FACTOR
        + usage.cache_read * price_read
        + usage.output * price_out
    )
    if model == "claude-haiku-5-5" and usage.prompt > HAIKU_LONG_PROMPT:
        total *= HAIKU_LONG_FACTOR
    return total / 1_000_000


class ClaudeClient:
    """Claude over the Messages API.

    Server-side refusal fallbacks are left off on purpose: they would answer with
    another model, and a benchmark run has to measure the model it names.
    """

    def __init__(self, model: str, effort: str = "medium") -> None:
        import anthropic

        if model not in PRICES:
            raise ValueError(f"no price for {model}; add it to PRICES so budgets work")
        self.name = model
        self.effort = effort
        self._client = anthropic.Anthropic(max_retries=5)

    def complete(self, request: Request) -> Reply:
        cached = {"type": "ephemeral"}
        response = self._client.messages.create(  # type: ignore[call-overload]
            model=self.name,
            max_tokens=16_000,
            # First breakpoint shares tools + system across tasks, second covers the run.
            system=[{"type": "text", "text": request.system, "cache_control": cached}],
            cache_control=cached,
            output_config={"effort": self.effort},
            tools=request.tools,
            messages=request.messages,
        )
        usage = response.usage
        return Reply(
            content=[block.to_dict() for block in response.content],
            stop_reason=str(response.stop_reason),
            usage=Usage(
                input=usage.input_tokens,
                output=usage.output_tokens,
                cache_read=usage.cache_read_input_tokens or 0,
                cache_write=usage.cache_creation_input_tokens or 0,
            ),
        )


class CassetteMiss(Exception):
    pass


class Cassette:
    """Records replies to a JSONL file, or replays them without calling the API.

    Use one file per model and effort level. ``inner=None`` means replay only: an
    unknown request raises ``CassetteMiss``.
    """

    def __init__(self, path: Path, name: str, inner: ModelClient | None = None) -> None:
        self.path, self.name, self.inner = path, name, inner
        self._replies: dict[str, Reply] = {}
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                entry = json.loads(line)
                reply = entry["reply"]
                self._replies[entry["key"]] = Reply(
                    reply["content"], reply["stop_reason"], Usage(**reply["usage"])
                )

    def _key(self, request: Request) -> str:
        body = json.dumps([self.name, asdict(request)], sort_keys=True)
        return hashlib.sha256(body.encode()).hexdigest()

    def complete(self, request: Request) -> Reply:
        key = self._key(request)
        if key in self._replies:
            return self._replies[key]
        if self.inner is None:
            raise CassetteMiss(f"no recording for this request in {self.path}")
        reply = self.inner.complete(request)
        self._replies[key] = reply
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as out:
            out.write(json.dumps({"key": key, "reply": asdict(reply)}) + "\n")
        return reply


class ReferenceClient:
    """Plays a task's gold sequence. It proves the runner and metrics work end to end;
    it says nothing about any model."""

    name = "reference"

    def __init__(self, task: Task) -> None:
        self._gold = task.gold

    def complete(self, request: Request) -> Reply:
        results: list[dict[str, Any] | None] = []
        for message in request.messages[1:]:
            if message["role"] == "user":
                results += [json.loads(block["content"]) for block in message["content"]]
        step = len(results)
        if step == len(self._gold):
            return Reply([{"type": "text", "text": "Done."}], "end_turn")
        call = self._gold[step]
        block = {
            "type": "tool_use",
            "id": f"call_{step}",
            "name": call.tool,
            "input": resolve(call.args, results),
        }
        return Reply([block], "tool_use")
