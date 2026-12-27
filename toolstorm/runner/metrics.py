"""Scores for one run, and summaries with confidence intervals."""

from __future__ import annotations

import random
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from toolstorm.runner.agent import Run
from toolstorm.runner.models import PRICES, Usage, cost_usd
from toolstorm.tasks.spec import GoldCall, Task, resolve
from toolstorm.tools.spec import ToolClass
from toolstorm.tools.toolbox import SUBMIT_ANSWER, CallRecord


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
    """Share of gold calls the agent made, in order, with the right tool or its alias."""
    arguments: float | None
    """Of those, the share whose exact-match arguments equal the gold ones."""
    wrong_tool_calls: int
    """Calls to a look-alike that isn't a correct form of any real tool."""
    duplicate_effects: int
    """Repeats of an identical successful call that isn't safe to repeat."""
    cost_usd: float


def _canonical(record: CallRecord) -> str | None:
    if record.name == SUBMIT_ANSWER:
        return SUBMIT_ANSWER
    if record.spec is None or not record.spec.is_correct_form:
        return None
    return record.spec.canonical


def align(gold: list[str], made: list[str | None]) -> list[tuple[int, int]]:
    """Longest common subsequence, as pairs of (gold index, call index)."""
    size = [[0] * (len(made) + 1) for _ in range(len(gold) + 1)]
    for i in reversed(range(len(gold))):
        for j in reversed(range(len(made))):
            size[i][j] = (
                1 + size[i + 1][j + 1]
                if gold[i] == made[j]
                else max(size[i + 1][j], size[i][j + 1])
            )
    pairs, i, j = [], 0, 0
    while i < len(gold) and j < len(made):
        if gold[i] == made[j]:
            pairs.append((i, j))
            i, j = i + 1, j + 1
        elif size[i + 1][j] >= size[i][j + 1]:
            i += 1
        else:
            j += 1
    return pairs


def _arguments_match(gold: GoldCall, record: CallRecord, results: list[dict | None]) -> bool:  # type: ignore[type-arg]
    if gold.tool == SUBMIT_ANSWER:
        return sorted(record.args.get("answer", [])) == sorted(gold.args["answer"])
    assert record.spec is not None
    op = record.spec.operation
    want = resolve(gold.args, results)
    return record.schema_ok and all(
        record.args.get(k) == want.get(k)
        for k in want.keys() | record.args.keys()
        if k not in op.free_text
    )


def score(task: Task, run: Run, setup: str, model: str, tool_count: int, seed: int) -> Result:
    calls = run.toolbox.calls
    pairs = align([g.tool for g in task.gold], [_canonical(c) for c in calls])
    results: list[dict | None] = [None] * len(task.gold)  # type: ignore[type-arg]
    for i, j in pairs:
        results[i] = calls[j].content if calls[j].ok else None
    matched = [_arguments_match(task.gold[i], calls[j], results) for i, j in pairs]

    seen: set[str] = set()
    duplicates = 0
    for c in calls:
        unsafe = c.spec and c.spec.tool_class in (ToolClass.CHECKABLE, ToolClass.UNCHECKABLE)
        if c.ok and unsafe:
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
        selection=len(pairs) / len(task.gold),
        arguments=sum(matched) / len(matched) if matched else None,
        wrong_tool_calls=sum(c.spec is not None and not c.spec.is_correct_form for c in calls),
        duplicate_effects=duplicates,
        cost_usd=_cost(model, run.usages),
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
