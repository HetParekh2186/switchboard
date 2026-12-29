"""Recall of a router, measured without calling any model.

At each step of a gold run the router gets the task and the steps so far, and scores a hit
if a correct tool is among its top k. The templates are split in two: tune on ``dev``, report
``test``.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from functools import cache

from switchboard.router import (
    EMBEDDING_ONLY,
    CoUsageGraph,
    Embedder,
    FastEmbedder,
    Router,
    RouterConfig,
    Step,
    ToolInfo,
)
from switchboard.router.cards import ToolCard
from switchboard.router.rerank import OnnxReranker, Reranker
from toolstorm.tasks import CATALOG_OF, Task, load_tasks
from toolstorm.tasks.spec import resolve
from toolstorm.tools.catalog import Catalog, build_catalog
from toolstorm.tools.spec import ToolClass, ToolSpec
from toolstorm.tools.toolbox import SUBMIT_ANSWER, Toolbox


def tool_info(spec: ToolSpec) -> ToolInfo:
    """What an MCP client would see. Never pass on variant or canonical. The read-only flag
    is published as readOnlyHint."""
    read_only = spec.tool_class is ToolClass.READ_ONLY
    return ToolInfo(spec.name, spec.description, spec.input_schema, spec.provider, read_only)


EXTRA_DEV = ("hard-dev", "hard-dev-2")


@cache
def split_of(template: str) -> str:
    """Every other template of each suite, in order of definition, is for testing. The extra
    hard templates are all for development."""
    if any(t.template == template for s in EXTRA_DEV for t in load_tasks(s)):
        return "dev"
    for suite in ("core", "hard"):
        names = list(dict.fromkeys(t.template for t in load_tasks(suite)))
        if template in names:
            return ("dev", "test")[names.index(template) % 2]
    raise ValueError(f"unknown template: {template}")


@dataclass(frozen=True)
class Moment:
    """One step of a gold run, as the router meets it."""

    task: Task
    history: tuple[Step, ...]
    tool: str
    first_use: bool


def moments(task: Task) -> list[Moment]:
    if task.id in _MOMENTS:
        return _MOMENTS[task.id]
    box = Toolbox(task.new_world(), build_catalog(50))
    results: list[dict[str, object] | None] = []
    history: list[Step] = []
    found = []
    for call in task.gold:
        if call.tool != SUBMIT_ANSWER:
            first = call.tool not in {s.tool for s in history}
            found.append(Moment(task, tuple(history), call.tool, first))
        record = box.call(call.tool, resolve(call.args, results))
        results.append(record.content if record.ok else None)
        history.append(Step(call.tool, json.dumps(record.content), record.ok))
    _MOMENTS[task.id] = found
    return found


_MOMENTS: dict[str, list[Moment]] = {}


@dataclass(frozen=True)
class Recall:
    steps: float
    """Share of all steps where a correct tool was shown."""
    first_uses: float
    """The same for steps that need a tool the run hasn't used yet. This is the hard part."""
    tasks: float
    """Share of tasks where a correct tool was shown at every step."""
    lookalikes: float
    """Tools shown per step that are a wrong version of the tool the step needs."""
    p50_ms: float
    p95_ms: float


def measure(
    tasks: Iterable[Task],
    catalog: Catalog,
    router: Router,
    new_task: Callable[[], None] = lambda: None,
) -> Recall:
    """``new_task`` is called before each task, to empty caches. Tasks from one template share
    sentences, so without it the later ones would look faster than a real request is."""
    hits: list[tuple[str, bool, bool]] = []
    lookalikes: list[int] = []
    times: list[float] = []
    for moment in (m for task in tasks for m in moments(task)):
        if not moment.history:
            new_task()
        start = time.perf_counter()
        shown = router.rank(moment.task.prompt, list(moment.history))
        times.append((time.perf_counter() - start) * 1000)
        specs = [s for t in shown if (s := catalog.get(t.name)) and s.canonical == moment.tool]
        hits.append((moment.task.id, moment.first_use, any(s.is_correct_form for s in specs)))
        lookalikes.append(sum(not s.is_correct_form for s in specs))
    first = [hit for _, is_first, hit in hits if is_first]
    missed = {task for task, _, hit in hits if not hit}
    times.sort()
    return Recall(
        steps=sum(h for _, _, h in hits) / len(hits),
        first_uses=sum(first) / len(first),
        tasks=1 - len(missed) / len({task for task, _, _ in hits}),
        lookalikes=sum(lookalikes) / len(lookalikes),
        p50_ms=times[len(times) // 2],
        p95_ms=times[int(len(times) * 0.95)],
    )


def traces(tasks: Iterable[Task]) -> list[list[str]]:
    """Gold runs as training data for the co-usage graph."""
    return [[c.tool for c in t.gold if c.tool != SUBMIT_ANSWER] for t in tasks]


def dev_graph() -> CoUsageGraph:
    """Learned from the dev templates only, so test templates stay unseen."""
    tasks = [t for suite in ("core", "hard") for t in load_tasks(suite)]
    return CoUsageGraph(traces(t for t in tasks if split_of(t.template) == "dev"))


HELD_OUT_SERVERS = {
    "adyen",
    "bitbucket",
    "dropbox",
    "mysql",
    "outlook_calendar",
    "outlook_mail",
    "teams",
}
"""One provider per service that the reranker never trains on. Chosen before any result."""


@dataclass(frozen=True)
class Setup:
    config: RouterConfig
    graph: CoUsageGraph
    cards: dict[str, ToolCard] = field(default_factory=dict)
    rerank: bool = True


def setups() -> dict[str, Setup]:
    """The baseline, the full router, and the full router with one stage added or removed."""
    from toolstorm.cards import load_cards

    full, graph = RouterConfig(), dev_graph()
    return {
        "embedding-only": Setup(EMBEDDING_ONLY, CoUsageGraph(), rerank=False),
        "router": Setup(full, graph),
        "+ cards": Setup(full, graph, load_cards()),
        "- reranker": Setup(full, graph, rerank=False),
        "- families": Setup(replace(full, families=False), graph),
        "- results": Setup(replace(full, results=False), graph),
        "- lookups": Setup(replace(full, lookups=0.0), graph),
        "- graph": Setup(full, CoUsageGraph()),
        "- sticky": Setup(replace(full, sticky=0), graph),
    }


def recall_table(
    suite: str,
    sizes: list[int],
    split: str,
    embedder: Embedder,
    names: list[str] | None = None,
    new_reranker: Callable[[], Reranker] | None = None,
) -> str:
    """Markdown table: one row per setup and tool count. Every task starts with empty caches, so
    no task or setup profits from another's work."""
    tasks = [t for t in load_tasks(suite) if split_of(t.template) == split]
    columns = [
        "setup",
        "tools",
        "recall@10",
        "first uses",
        "whole tasks",
        "look-alikes",
        "p50 ms",
        "p95 ms",
    ]
    lines = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    for size in sizes:
        catalog = build_catalog(size, CATALOG_OF[suite]).shuffled(0)
        tools = [tool_info(s) for s in catalog.tools]
        embedder.embed([text for t in tools for text in (t.text, t.description)])
        for name, setup in setups().items():
            if names is not None and name not in names:
                continue
            reranker = new_reranker() if new_reranker and setup.rerank else None
            own = embedder.copy() if isinstance(embedder, FastEmbedder) else embedder
            router = Router(tools, own, setup.config, setup.graph, setup.cards, reranker)

            def new_task(own: Embedder = own, reranker: Reranker | None = reranker) -> None:
                for model in (own, reranker):
                    if isinstance(model, FastEmbedder | OnnxReranker):
                        model.forget()

            r = measure(tasks, catalog, router, new_task)
            lines.append(
                f"| {name} | {size} | {r.steps:.1%} | {r.first_uses:.1%} | {r.tasks:.1%} "
                f"| {r.lookalikes:.2f} | {r.p50_ms:.1f} | {r.p95_ms:.1f} |"
            )
    return "\n".join(lines)
