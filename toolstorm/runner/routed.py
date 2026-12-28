"""Runs an agent on the tools that Switchboard's router picks."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from switchboard.router import Router, Session, Step
from switchboard.router.session import FIND_DESCRIPTION, FIND_SCHEMA, FIND_TOOLS
from toolstorm.runner.agent import SYSTEM
from toolstorm.tools.catalog import Catalog
from toolstorm.tools.spec import ToolSpec
from toolstorm.tools.toolbox import CallRecord

FIND_PARAM = {"name": FIND_TOOLS, "description": FIND_DESCRIPTION, "input_schema": FIND_SCHEMA}


@dataclass
class Routed:
    catalog: Catalog
    router: Router
    name: str
    search: bool = True
    """Offer find_tools. Off for the plain embedding baseline."""
    system: str = SYSTEM

    def start(self, task: str) -> RoutedView:
        return RoutedView(self.catalog, Session(self.router, task), self.search)


class RoutedView:
    def __init__(self, catalog: Catalog, session: Session, search: bool) -> None:
        self._catalog, self._session = catalog, session
        self.extra: list[dict[str, Any]] = [FIND_PARAM] if search else []

    def step(self, calls: list[CallRecord]) -> list[ToolSpec]:
        history = [
            Step(c.name, json.dumps(c.content), c.ok) for c in calls if self._catalog.get(c.name)
        ]
        return self._specs([t.name for t in self._session.step(history)])

    def answer(self, name: str, args: dict[str, Any]) -> tuple[dict[str, Any], list[ToolSpec]]:
        """Handle a call to one of the ``extra`` tools: its result, and tools to add."""
        query = args.get("query")
        if not isinstance(query, str) or not query.strip() or set(args) != {"query"}:
            return {"error": f"{name} takes one text argument: query"}, []
        new, known = self._session.find(query)
        result: dict[str, Any] = {
            "added": [{"name": t.name, "description": t.description} for t in new]
        }
        if known:
            result["already_available"] = [t.name for t in known]
        return result, self._specs([t.name for t in new])

    def _specs(self, names: list[str]) -> list[ToolSpec]:
        return [s for n in names if (s := self._catalog.get(n))]
