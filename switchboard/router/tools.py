"""What the router knows about a tool: only what its MCP server publishes."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

_WORD = re.compile(r"[a-z0-9]+")


def words(text: str) -> list[str]:
    """Lowercase words, with plurals and common endings cut so issue matches issues."""
    return [_stem(w) for w in _WORD.findall(text.lower())]


def _stem(word: str) -> str:
    for ending in ("ing", "ed", "es", "s", "e"):
        if word.endswith(ending) and len(word) - len(ending) >= 3:
            return word[: -len(ending)]
    return word


@dataclass(frozen=True)
class ToolInfo:
    name: str
    description: str
    input_schema: dict[str, Any]
    server: str
    """The MCP server the tool came from, such as github or google_calendar."""
    read_only: bool = False
    """The server's readOnlyHint."""

    @property
    def own_words(self) -> list[str]:
        """Words of the name without the server's."""
        prefix = words(self.server.replace("_", " "))
        name = words(self.name.replace("_", " "))
        return name[len(prefix) :] if name[: len(prefix)] == prefix else name

    @property
    def text(self) -> str:
        """Name and description, for embedding."""
        return f"{self.name.replace('_', ' ')}. {self.description}"

    @property
    def full_text(self) -> str:
        """Everything published, parameters included, for keyword search."""
        params = self.input_schema.get("properties", {})
        described = [f"{name} {p.get('description', '')}" for name, p in params.items()]
        return " ".join([self.text, *described])
