"""Runs a grid of tasks x tool counts x seeds, with a spending limit and resume."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

from toolstorm.runner.agent import LoadAll, ToolSelector, run_agent
from toolstorm.runner.metrics import Result, score
from toolstorm.runner.models import PRICES, ModelClient, Reply, cost_usd
from toolstorm.tasks import CATALOG_OF
from toolstorm.tasks.spec import Task
from toolstorm.tools.catalog import Catalog, build_catalog


class BudgetReached(Exception):
    pass


class Budget:
    def __init__(self, limit_usd: float) -> None:
        self.limit_usd, self.spent_usd = limit_usd, 0.0

    def add(self, model: str, reply: Reply) -> None:
        if model in PRICES:
            self.spent_usd += cost_usd(model, reply.usage)
        if self.spent_usd > self.limit_usd:
            raise BudgetReached(f"spent ${self.spent_usd:.2f} of ${self.limit_usd:.2f}")


def load_results(path: Path) -> list[Result]:
    if not path.exists():
        return []
    return [Result(**json.loads(line)) for line in path.read_text(encoding="utf-8").splitlines()]


def pick_tasks(tasks: list[Task], limit: int | None) -> list[Task]:
    """An even spread over templates: first instance of each, then the second, ..."""
    if limit is None:
        return tasks
    return sorted(tasks, key=lambda t: t.id.rsplit("-", 1)[1])[:limit]


def run_grid(
    tasks: list[Task],
    client_for: Callable[[Task], ModelClient],
    tool_counts: list[int],
    seeds: int,
    out: Path,
    budget: Budget,
    log: Callable[[str], None] = print,
    suite: str = "core",
    new_selector: Callable[[Catalog], ToolSelector] = LoadAll,
) -> list[Result]:
    """Append one line per finished run to ``out``, skipping runs already there.

    A run cut off by the budget is dropped, not scored as a failure.
    """
    results = load_results(out)
    done = {(r.setup, r.model, r.tool_count, r.seed, r.task_id) for r in results}
    out.parent.mkdir(parents=True, exist_ok=True)
    for count in tool_counts:
        for seed in range(seeds):
            catalog = build_catalog(count, CATALOG_OF[suite]).shuffled(seed)
            selector = new_selector(catalog)
            for task in tasks:
                client = client_for(task)
                model = client.name
                if (selector.name, model, count, seed, task.id) in done:
                    continue

                def spend(reply: Reply, model: str = model) -> None:
                    budget.add(model, reply)

                try:
                    run = run_agent(task, client, selector, catalog, seed=seed, on_reply=spend)
                except BudgetReached as exc:
                    log(f"stopped: {exc}")
                    return results
                result = score(task, run, selector.name, model, count, seed)
                results.append(result)
                with out.open("a", encoding="utf-8") as file:
                    file.write(json.dumps(asdict(result)) + "\n")
                mark = "ok  " if result.success else "FAIL"
                log(f"{mark} {task.id} tools={count} seed={seed} {result.failure or ''}")
    return results
