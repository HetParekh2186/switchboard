"""Tool cards: what a tool is for, in the words people use to ask for it.

A model writes them once, offline, from what the MCP server publishes. They are keyed by the
tool's definition, so a changed tool needs a new card.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from switchboard.router.tools import ToolInfo

SYSTEM = """\
You write cards for a catalog of tools. A search engine uses them to find the right tool for a \
request, so they must say what each tool really does and use the words people would use.

Work only from the definitions you are given. Don't invent abilities, limits or parameters. \
Tools in one batch are often easy to confuse. Read the descriptions, the parameters and their \
defaults closely, and say what sets each one apart.

For each tool, write:
- description: one plain sentence on what the tool does, including anything that limits its \
effect, such as a test account, a check without changes, or a cap on results.
- use_when: one short sentence.
- avoid_when: one short sentence that names the tool to use instead, if one is listed.
- requests: 5 different things a person might write that need this tool, at most 15 words each. \
Vary the wording. Don't use the tool's name. In two of them, leave out the step this tool does: \
ask for a result that can't be reached without it.

Return one card for each tool, with its id."""

_TEXT = {"type": "string"}
_CARD = {
    "id": {"type": "integer"},
    "description": _TEXT,
    "use_when": _TEXT,
    "avoid_when": _TEXT,
    "requests": {"type": "array", "items": _TEXT},
}
SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "cards": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": _CARD,
                "required": list(_CARD),
                "additionalProperties": False,
            },
        }
    },
    "required": ["cards"],
    "additionalProperties": False,
}


@dataclass(frozen=True)
class ToolCard:
    description: str
    use_when: str
    avoid_when: str
    requests: tuple[str, ...]


def card_key(tool: ToolInfo) -> str:
    """Identifies a tool's published definition."""
    published = [tool.name, tool.description, tool.input_schema, tool.server, tool.read_only]
    return hashlib.sha256(json.dumps(published, sort_keys=True).encode()).hexdigest()[:16]


@dataclass(frozen=True)
class Batch:
    """Tools of one server to describe together, so the model can tell them apart."""

    tools: tuple[ToolInfo, ...]
    others: tuple[str, ...]
    """Names of the server's other tools."""

    @property
    def prompt(self) -> str:
        shown = [
            {
                "id": i,
                "name": t.name,
                "description": t.description,
                "parameters": t.input_schema.get("properties", {}),
                "required": t.input_schema.get("required", []),
                "read_only": t.read_only,
            }
            for i, t in enumerate(self.tools)
        ]
        lines = "\n".join(json.dumps(t, ensure_ascii=False) for t in shown)
        others = ", ".join(self.others) or "none"
        return f"Server: {self.tools[0].server}\n\nTools:\n{lines}\n\nOther tools on it: {others}"

    def parse(self, reply: str) -> dict[str, ToolCard]:
        """Usable cards by ``card_key``. A missing or empty one is left out, to be retried."""
        cards = {}
        for raw in json.loads(reply)["cards"]:
            requests = tuple(r.strip() for r in raw["requests"] if r.strip())
            if 0 <= raw["id"] < len(self.tools) and raw["description"].strip() and requests:
                cards[card_key(self.tools[raw["id"]])] = ToolCard(
                    raw["description"].strip(),
                    raw["use_when"].strip(),
                    raw["avoid_when"].strip(),
                    requests,
                )
        return cards


def batches(tools: list[ToolInfo], done: set[str], size: int = 8) -> list[Batch]:
    """Tools without a card, with the most similar descriptions side by side."""
    by_server: dict[str, list[ToolInfo]] = defaultdict(list)
    for tool in sorted(tools, key=lambda t: (t.server, t.description, t.name)):
        by_server[tool.server].append(tool)
    found = []
    for members in by_server.values():
        missing = [t for t in members if card_key(t) not in done]
        for start in range(0, len(missing), size):
            chosen = tuple(missing[start : start + size])
            others = tuple(t.name for t in members if t not in chosen)
            found.append(Batch(chosen, others))
    return found
