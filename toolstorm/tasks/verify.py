"""The Phase 1 gate: every checker must accept its reference solution and reject
broken ones. A task whose checker can't tell them apart never enters the benchmark."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace

from toolstorm.tasks.spec import GoldCall, Task, replay
from toolstorm.tools.catalog import PROVIDERS, Catalog, all_tools
from toolstorm.tools.spec import ToolClass
from toolstorm.tools.toolbox import SUBMIT_ANSWER, Toolbox
from toolstorm.world import World

Steps = list[tuple[int, GoldCall]]


@dataclass(frozen=True)
class Problem:
    task_id: str
    solution: str
    message: str


def _run(task: Task, steps: Steps, catalog: Catalog) -> tuple[World, Toolbox]:
    toolbox = Toolbox(task.new_world(), catalog)
    replay(steps, toolbox)
    return toolbox.world, toolbox


def _mutates(call: GoldCall, catalog: Catalog) -> bool:
    spec = catalog.get(call.tool)
    return call.tool == SUBMIT_ANSWER or (
        spec is not None and spec.tool_class is not ToolClass.READ_ONLY
    )


def _on_rival(call: GoldCall, catalog: Catalog) -> GoldCall:
    spec = catalog.get(call.tool)
    assert spec is not None
    rival = PROVIDERS[spec.operation.toolkit][1]
    return replace(call, tool=f"{rival}_{spec.operation.name}")


def broken_solutions(task: Task, catalog: Catalog) -> Iterator[tuple[str, Steps]]:
    """Realistic ways to get this task wrong, one mistake at a time."""
    steps = list(enumerate(task.gold))
    yield "does nothing", []
    for index, call in steps:
        if not _mutates(call, catalog):
            continue
        label = f"step {index} ({call.tool})"
        without = [s for s in steps if s[0] != index]
        yield f"skips {label}", without
        if call.tool == SUBMIT_ANSWER:
            wrong = GoldCall(call.tool, {"answer": [*call.args["answer"], "9999"]})
            yield f"adds a wrong item in {label}", [*without, (index, wrong)]
            continue
        rival = _on_rival(call, catalog)
        yield (
            f"uses the wrong provider in {label}",
            [(i, rival if i == index else c) for i, c in steps],
        )


def extra_effect_solutions(task: Task, catalog: Catalog) -> Iterator[tuple[str, Steps]]:
    """The gold run plus one more call: a repeat, as after a lost response, or the same
    action on another provider."""
    steps = list(enumerate(task.gold))
    for index, call in steps:
        if call.tool == SUBMIT_ANSWER or not _mutates(call, catalog):
            continue
        yield f"repeats step {index} ({call.tool})", [*steps, (index, call)]
        yield (
            f"repeats step {index} ({call.tool}) on another provider",
            [*steps, (index, _on_rival(call, catalog))],
        )


def verify_task(task: Task, catalog: Catalog) -> list[Problem]:
    problems: list[Problem] = []
    world, toolbox = _run(task, list(enumerate(task.gold)), catalog)
    for record in toolbox.calls:
        if not record.ok:
            problems.append(Problem(task.id, "reference", f"{record.name}: {record.content}"))
    failure = task.grade(world)
    if failure:
        problems.append(Problem(task.id, "reference", f"rejected: {failure}"))
    gold_diff = world.diff()

    for name, steps in broken_solutions(task, catalog):
        broken, _ = _run(task, steps, catalog)
        if task.grade(broken) is None:
            problems.append(Problem(task.id, name, "accepted a broken solution"))
    for name, steps in extra_effect_solutions(task, catalog):
        extra, _ = _run(task, steps, catalog)
        # Idempotent repeats and calls the tool refused leave the world as it was.
        if extra.diff() != gold_diff and task.grade(extra) is None:
            problems.append(Problem(task.id, name, "accepted an extra side effect"))
    return problems


def verify_all(tasks: list[Task]) -> list[Problem]:
    catalog = Catalog(tuple(all_tools()))
    return [problem for task in tasks for problem in verify_task(task, catalog)]
