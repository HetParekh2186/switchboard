"""Scores for one run, and summaries with confidence intervals."""

from __future__ import annotations

import json
import random
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from toolstorm.runner.agent import Run
from toolstorm.runner.models import PRICES, Usage, cost_usd
from toolstorm.tasks.spec import Task, resolve, same_items
from toolstorm.tools.catalog import Catalog
from toolstorm.tools.spec import ToolClass, ToolSpec
from toolstorm.tools.toolbox import SUBMIT_ANSWER, CallRecord, Toolbox
from toolstorm.world import ToolError, World


@dataclass(frozen=True)
class Result:
    task_id: str
    tier: str
    setup: str
    model: str
    tool_count: int
    seed: int
    status: str
    success: bool
    failure: str | None
    steps: int
    tokens_per_step: float
    selection: float
    """Share of the gold steps that change something or submit an answer for which the agent
    used a right tool, in any order. See ``credit``."""
    arguments: float | None
    """Of those, the share where the call had the same effect as the gold step."""
    wrong_tool_calls: int
    """Calls to a look-alike that neither acted as the real tool nor did a gold step."""
    duplicate_effects: int
    """Repeats of an identical successful call that isn't safe to repeat."""
    cost_usd: float
    searches: int = 0
    """Calls to find_tools."""
    tools_shown: int | None = None
    """Tools the model could call by the end. Not recorded in older results."""


Atom = tuple[str, str, str, str]
"""One changed field: provider/table, row, field, new value."""


@dataclass(frozen=True)
class _Step:
    """A gold step that changes something, with the world as it was just before it."""

    tool: str
    spec: ToolSpec
    args: dict[str, Any]
    before: World
    effect: frozenset[Atom]


def _plain(value: Any) -> Any:
    """Trailing whitespace is never a difference that matters."""
    if isinstance(value, str):
        return value.rstrip()
    if isinstance(value, list):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    return value


def _effect(world: World, spec: ToolSpec, args: dict[str, Any]) -> frozenset[Atom]:
    """What a call would change if it ran in this world. Empty if the tool refuses it."""
    after = world.clone()
    try:
        spec.run(after, args)
    except ToolError:
        return frozenset()
    atoms: set[Atom] = set()
    for provider, tables in after.state.items():
        old_tables = world.state.get(provider) or world.fixture[after.toolkit_of[provider]]
        for table in old_tables.keys() | tables.keys():
            old, new = old_tables.get(table, {}), tables.get(table, {})
            where = f"{provider}/{table}"
            atoms |= {(where, key, "", "removed") for key in old.keys() - new.keys()}
            for key, row in new.items():
                was = old.get(key)
                if row == was:
                    continue
                atoms |= {
                    (where, key, f, json.dumps(_plain(v), sort_keys=True))
                    for f, v in row.items()
                    if was is None or f not in was or was[f] != v
                }
    return frozenset(atoms)


def _gold_steps(task: Task, catalog: Catalog) -> list[_Step]:
    """Replay the gold run and keep the steps that change something."""
    box = Toolbox(task.new_world(), catalog)
    results: list[dict[str, Any] | None] = []
    steps = []
    for call in task.gold:
        args = resolve(call.args, results)
        spec = catalog.get(call.tool)
        if spec is not None and spec.tool_class is not ToolClass.READ_ONLY:
            before = box.world.clone()
            steps.append(_Step(call.tool, spec, args, before, _effect(before, spec, args)))
        record = box.call(call.tool, args)
        results.append(record.content if record.ok else None)
    return steps


def _same_effect(step: _Step, call: CallRecord, allowed: frozenset[Atom] | None = None) -> bool:
    """Would this call have done what the gold step did? With ``allowed`` it may do more,
    as long as every extra change is one that the gold run makes too."""
    if call.spec is None or not call.ok:
        return False
    made = _effect(step.before, call.spec, call.args)
    # The agent picks its own wording, so give the gold step the same wording.
    wording = {k: call.args[k] for k in step.spec.operation.free_text if k in call.args}
    want = _effect(step.before, step.spec, {**step.args, **wording}) if wording else step.effect
    if allowed is None:
        return bool(want) and made == want
    return bool(want) and want < made <= allowed | want


@dataclass(frozen=True)
class Credit:
    steps: int
    right_tool: int
    right_arguments: int
    calls: frozenset[int]
    """Calls that did a gold step."""


def credit(task: Task, calls: list[CallRecord], catalog: Catalog) -> Credit:
    """Match gold steps to calls by effect, in any order.

    Only steps that change something, or submit the answer, are scored. There are many
    valid ways to look something up, so reads count for nothing here.
    """
    steps = _gold_steps(task, catalog)
    used: set[int] = set()
    todo: list[_Step] = []

    def take(step: _Step, fits: Callable[[CallRecord], bool]) -> bool:
        for j, call in enumerate(calls):
            if j not in used and fits(call):
                used.add(j)
                return True
        return False

    # Identical calls first: they need no simulation.
    for step in steps:
        if not take(
            step,
            lambda c, s=step: c.ok and c.name == s.tool and c.args == s.args,  # type: ignore[misc]
        ):
            todo.append(step)
    todo = [s for s in todo if not take(s, lambda c, s=s: _same_effect(s, c))]  # type: ignore[misc]
    # One call may do several steps at once, like one update that covers six rows.
    allowed = frozenset().union(*(s.effect for s in steps)) if steps else frozenset()
    missed = []
    for step in todo:
        batch = next((j for j, c in enumerate(calls) if _same_effect(step, c, allowed)), None)
        if batch is None:
            missed.append(step)
        else:
            used.add(batch)
    done, right_arguments = frozenset(used), len(steps) - len(missed)
    # What is left: the right tool, called with the wrong arguments.
    wrong_arguments = sum(
        take(
            s,
            lambda c, s=s: (  # type: ignore[misc]
                c.spec is not None
                and c.spec.canonical == s.tool
                and c.spec.acts_as_real(c.args, c.content)
            ),
        )
        for s in missed
    )
    total, right_tool = len(steps), right_arguments + wrong_arguments

    gold_answer = next((g for g in task.gold if g.tool == SUBMIT_ANSWER), None)
    if gold_answer:
        total += 1
        answers = [c.args for c in calls if c.name == SUBMIT_ANSWER and c.ok]
        if answers:
            right_tool += 1
            right_arguments += same_items(answers[-1]["answer"], gold_answer.args["answer"])
    return Credit(total, right_tool, right_arguments, done)


def score(task: Task, run: Run, setup: str, model: str, tool_count: int, seed: int) -> Result:
    calls = run.toolbox.calls
    credited = credit(task, calls, run.toolbox.catalog)

    seen: set[str] = set()
    duplicates = 0
    for c in calls:
        unsafe = c.spec and c.spec.tool_class in (ToolClass.CHECKABLE, ToolClass.UNCHECKABLE)
        if c.ok and unsafe and not c.content.get("dry_run"):
            key = repr((c.name, sorted(c.args.items(), key=lambda kv: kv[0])))
            duplicates += key in seen
            seen.add(key)

    failure = task.grade(run.toolbox.world)
    if failure is None and run.status != "completed":
        failure = f"run ended with {run.status}"
    return Result(
        task_id=task.id,
        tier=task.tier.value,
        setup=setup,
        model=model,
        tool_count=tool_count,
        seed=seed,
        status=run.status,
        success=failure is None,
        failure=failure,
        steps=len(run.usages),
        tokens_per_step=sum(u.prompt for u in run.usages) / max(len(run.usages), 1),
        selection=credited.right_tool / credited.steps,
        arguments=(credited.right_arguments / credited.right_tool if credited.right_tool else None),
        wrong_tool_calls=sum(
            c.spec is not None
            and not c.spec.acts_as_real(c.args, c.content)
            and j not in credited.calls
            for j, c in enumerate(calls)
        ),
        duplicate_effects=duplicates,
        cost_usd=_cost(model, run.usages),
        searches=run.searches,
        tools_shown=len(run.shown),
    )


def _cost(model: str, usages: Iterable[Usage]) -> float:
    return sum(cost_usd(model, u) for u in usages) if model in PRICES else 0.0


Metric = Callable[[Result], float | None]

METRICS: dict[str, Metric] = {
    "task success": lambda r: float(r.success),
    "selection accuracy": lambda r: r.selection,
    "argument accuracy": lambda r: r.arguments,
    "wrong-tool calls": lambda r: float(r.wrong_tool_calls),
    "duplicate effects": lambda r: float(r.duplicate_effects),
    "tokens per step": lambda r: r.tokens_per_step,
    "tools shown": lambda r: r.tools_shown,
    "tool searches": lambda r: float(r.searches),
    "cost (USD)": lambda r: r.cost_usd,
}


def mean_ci(results: list[Result], metric: Metric, draws: int = 1000) -> tuple[float, float, float]:
    """Mean and 95% bootstrap interval. Resamples tasks, not runs, because seeds of the
    same task aren't independent."""
    by_task: dict[str, list[float]] = defaultdict(list)
    for r in results:
        value = metric(r)
        if value is not None:
            by_task[r.task_id].append(value)
    if not by_task:
        return (float("nan"),) * 3
    groups = [(sum(v), len(v)) for v in by_task.values()]

    def pooled(sample: list[tuple[float, int]]) -> float:
        return sum(s for s, _ in sample) / sum(n for _, n in sample)

    rng = random.Random(0)
    means = sorted(pooled(rng.choices(groups, k=len(groups))) for _ in range(draws))
    return pooled(groups), means[int(0.025 * draws)], means[int(0.975 * draws) - 1]


def summary_table(results: list[Result]) -> str:
    """Markdown table: one row per setup, model, tool count and tier."""
    cells: dict[tuple[str, str, int, str], list[Result]] = defaultdict(list)
    for r in results:
        cells[(r.setup, r.model, r.tool_count, r.tier)].append(r)
        cells[(r.setup, r.model, r.tool_count, "all")].append(r)
    header = ["setup", "model", "tools", "tier", "runs", *METRICS]
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    for key in sorted(cells):
        row = [str(k) for k in key] + [str(len(cells[key]))]
        for metric in METRICS.values():
            mean, low, high = mean_ci(cells[key], metric)
            row.append(f"{mean:.3g} [{low:.3g}, {high:.3g}]")
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)
