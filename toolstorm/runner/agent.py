"""The agent loop. A ``ToolSelector`` decides which tools the model sees at each step."""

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


class ToolSelector(Protocol):
    name: str

    def select(self, task: str, calls: list[CallRecord]) -> list[ToolSpec]: ...


@dataclass
class LoadAll:
    """Baseline: every tool on every step."""

    catalog: Catalog
    name: str = "load-all"

    def select(self, task: str, calls: list[CallRecord]) -> list[ToolSpec]:
        return list(self.catalog.tools)


@dataclass
class Run:
    status: str
    """completed, step_limit, or the API stop reason that ended the run early."""
    toolbox: Toolbox
    usages: list[Usage] = field(default_factory=list)


def tool_params(specs: list[ToolSpec]) -> list[dict[str, Any]]:
    params = [
        {"name": s.name, "description": s.description, "input_schema": s.input_schema}
        for s in specs
    ]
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
    for _ in range(max_steps or 2 * len(task.gold) + 10):
        tools = tool_params(selector.select(task.prompt, toolbox.calls))
        reply = client.complete(Request(SYSTEM, tools, list(messages), seed))
        run.usages.append(reply.usage)
        on_reply(reply)
        if reply.stop_reason != "tool_use":
            run.status = "completed" if reply.stop_reason == "end_turn" else reply.stop_reason
            break
        results = []
        for call in reply.tool_calls:
            record = toolbox.call(call.name, call.args)
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": call.id,
                    "content": json.dumps(record.content),
                    "is_error": not record.ok,
                }
            )
        messages.append({"role": "assistant", "content": reply.content})
        messages.append({"role": "user", "content": results})
    return run
