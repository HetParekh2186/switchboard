"""The agent loop. A ``ToolSelector`` decides which tools the model sees.

The first request lists some tools, and later ones may add to them in a system message. The
``tools`` list and everything already sent never change: current Claude models reject a
conversation that was edited, and an edit would also restart the prompt cache.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from toolstorm.runner.models import Message, ModelClient, Reply, Request, Usage
from toolstorm.tasks.spec import Task
from toolstorm.tools.catalog import Catalog
from toolstorm.tools.spec import ToolSpec
from toolstorm.tools.toolbox import (
    SUBMIT_ANSWER,
    SUBMIT_DESCRIPTION,
    SUBMIT_SCHEMA,
    CallRecord,
    Toolbox,
)

SYSTEM = (
    "You complete tasks by calling tools. Do exactly what the task asks and nothing else. "
    "Nobody can answer questions, so work with what the task gives you. If the task asks for "
    f"an answer, record it with {SUBMIT_ANSWER}. When everything is done, reply without "
    "calling a tool."
)


class ToolView(Protocol):
    """The tools of one run."""

    extra: list[dict[str, Any]]
    """Definitions of tools that the view answers itself, such as find_tools."""

    def step(self, calls: list[CallRecord]) -> list[ToolSpec]:
        """Tools to add before the next step."""
        ...

    def answer(self, name: str, args: dict[str, Any]) -> tuple[dict[str, Any], list[ToolSpec]]:
        """The result of a call to an extra tool, and tools to add."""
        ...


class ToolSelector(Protocol):
    name: str

    def start(self, task: str) -> ToolView: ...


@dataclass
class LoadAll:
    """Baseline: every tool from the start."""

    catalog: Catalog
    name: str = "load-all"

    def start(self, task: str) -> LoadAllView:
        return LoadAllView(self.catalog)


class LoadAllView:
    def __init__(self, catalog: Catalog) -> None:
        self._waiting = list(catalog.tools)
        self.extra: list[dict[str, Any]] = []

    def step(self, calls: list[CallRecord]) -> list[ToolSpec]:
        tools, self._waiting = self._waiting, []
        return tools

    def answer(self, name: str, args: dict[str, Any]) -> tuple[dict[str, Any], list[ToolSpec]]:
        raise NotImplementedError


@dataclass
class Run:
    status: str
    """completed, step_limit, or the API stop reason that ended the run early."""
    toolbox: Toolbox
    usages: list[Usage] = field(default_factory=list)
    searches: int = 0
    """Calls to find_tools."""
    shown: set[str] = field(default_factory=set)
    """Names of the catalog tools the model could call by the end."""


def _definition(spec: ToolSpec) -> dict[str, Any]:
    return {
        "name": spec.name,
        "description": spec.description,
        "input_schema": spec.input_schema,
    }


def _addition(specs: list[ToolSpec]) -> Message:
    return {
        "role": "system",
        "content": [
            {
                "type": "tool_addition",
                "tool": {"type": "tool_definition", "definition": _definition(s)},
            }
            for s in specs
        ],
    }


def tool_params(specs: list[ToolSpec]) -> list[dict[str, Any]]:
    params = [_definition(s) for s in specs]
    params.append(
        {"name": SUBMIT_ANSWER, "description": SUBMIT_DESCRIPTION, "input_schema": SUBMIT_SCHEMA}
    )
    return params


def run_agent(
    task: Task,
    client: ModelClient,
    selector: ToolSelector,
    catalog: Catalog,
    *,
    seed: int = 0,
    max_steps: int | None = None,
    on_reply: Callable[[Reply], None] = lambda reply: None,
) -> Run:
    """Run one task to the end. ``on_reply`` may raise to stop it, e.g. on budget."""
    toolbox = Toolbox(task.new_world(), catalog)
    run = Run("step_limit", toolbox)
    messages: list[Message] = [{"role": "user", "content": task.prompt}]
    view = selector.start(task.prompt)
    first = view.step([])
    run.shown |= {s.name for s in first}
    tools = tool_params(first) + view.extra
    answered_by_view = {t["name"] for t in view.extra}
    for _ in range(max_steps or 2 * len(task.gold) + 10):
        reply = client.complete(Request(SYSTEM, tools, list(messages), seed))
        run.usages.append(reply.usage)
        on_reply(reply)
        if reply.stop_reason != "tool_use":
            run.status = "completed" if reply.stop_reason == "end_turn" else reply.stop_reason
            break
        results, added = [], []
        for call in reply.tool_calls:
            if call.name in answered_by_view:
                content, found = view.answer(call.name, call.args)
                ok = "error" not in content
                run.searches += 1
                added += found
            else:
                if catalog.get(call.name) and call.name not in run.shown:
                    record = toolbox.refuse(call.name, call.args, "This tool is not available")
                else:
                    record = toolbox.call(call.name, call.args)
                content, ok = record.content, record.ok
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": call.id,
                    "content": json.dumps(content),
                    "is_error": not ok,
                }
            )
        messages.append({"role": "assistant", "content": reply.content})
        messages.append({"role": "user", "content": results})
        added += view.step(toolbox.calls)
        if added:
            messages.append(_addition(added))
            run.shown |= {s.name for s in added}
    return run
