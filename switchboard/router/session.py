"""The tools one agent run can see. The set only grows.

Taking tools away again would save nothing: their definitions stay in the conversation, and
editing that would throw away the prompt cache and the model's earlier thinking.
"""

from __future__ import annotations

from typing import Any

from switchboard.router.router import Router, Step
from switchboard.router.tools import ToolInfo

FIND_TOOLS = "find_tools"
FIND_DESCRIPTION = (
    "Search for more tools. You only see the tools that seem to fit the task. If none of them "
    "does what you need next, describe that one action here, and name the service it is on. "
    "The tools found can be called right away."
)
FIND_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "query": {
            "type": "string",
            "description": "The action you need, e.g. 'add a label to a GitHub issue'.",
        }
    },
    "required": ["query"],
    "additionalProperties": False,
}


class Session:
    def __init__(self, router: Router, task: str, per_step: int = 10, per_search: int = 5) -> None:
        self._router, self._task = router, task
        self._per_step, self._per_search = per_step, per_search
        self._history: list[Step] = []
        self.shown: dict[str, ToolInfo] = {}

    def step(self, history: list[Step]) -> list[ToolInfo]:
        """Tools to add before the next step: the router's choice, without those shown before."""
        self._history = list(history)
        return self._add(self._router.rank(self._task, history, self._per_step))

    def find(self, query: str) -> tuple[list[ToolInfo], list[ToolInfo]]:
        """Answers ``find_tools``: tools to add, and tools shown before that fit as well."""
        found = self._router.find(query, self._task, self._history)
        known = [t for t in found[: self._per_search] if t.name in self.shown]
        new = [t for t in found if t.name not in self.shown][: self._per_search]
        return self._add(new), known

    def _add(self, tools: list[ToolInfo]) -> list[ToolInfo]:
        new = [t for t in tools if t.name not in self.shown]
        self.shown |= {t.name: t for t in new}
        return new
