"""Command line for ToolStorm. ``toolstorm --help`` lists the commands."""

from __future__ import annotations

import argparse
import asyncio
import json
from collections import Counter
from collections.abc import Callable
from functools import partial
from pathlib import Path

from toolstorm.runner.agent import LoadAll, ToolSelector, tool_params
from toolstorm.runner.grid import Budget, load_results, pick_tasks, run_grid
from toolstorm.runner.metrics import summary_table
from toolstorm.runner.models import PRICES, Cassette, ClaudeClient, ModelClient, ReferenceClient
from toolstorm.tasks import CATALOG_OF, Task, load_tasks
from toolstorm.tasks.verify import verify_all
from toolstorm.tools import SUITES, TIERS, Catalog, build_catalog
from toolstorm.tools.toolbox import Toolbox

RERANKER = Path("models/reranker")
SETUPS = ("load-all", "embedding-only", "switchboard")


def _verify(args: argparse.Namespace) -> int:
    tasks = load_tasks(args.suite)
    problems = verify_all(tasks, CATALOG_OF[args.suite])
    for p in problems:
        print(f"{p.task_id}: {p.solution}: {p.message}")
    print(f"{len(tasks)} tasks checked, {len(problems)} problems")
    return 1 if problems else 0


def _stats(args: argparse.Namespace) -> int:
    tasks = load_tasks(args.suite)
    print("Tasks:", dict(Counter(t.tier.value for t in tasks)), "total", len(tasks))
    print("\nTools  Schema tokens per step, load-all (rough: characters / 4)")
    for size in TIERS:
        chars = len(json.dumps(tool_params(list(build_catalog(size, args.suite).tools))))
        print(f"{size:>5}  ~{chars // 4:,}")
    return 0


def _run(args: argparse.Namespace) -> int:
    tasks = load_tasks(args.suite)
    if args.split:
        from toolstorm.recall import split_of

        tasks = [t for t in tasks if split_of(t.template) == args.split]
    tasks = pick_tasks(tasks, args.limit)
    slug = f"{args.model}-{args.effort}"
    suite = "" if args.suite == "core" else f"{args.suite}-"
    out = args.out or Path("results") / f"{args.setup}-{suite}{slug}.jsonl"
    budget = Budget(float("inf") if args.replay else args.budget_usd)
    client_for = _client_factory(args, slug)
    new_selector = _selector_factory(args)
    run_grid(
        tasks, client_for, args.tools, args.seeds, out, budget,
        suite=args.suite, new_selector=new_selector,
    )  # fmt: skip
    print(f"\n{summary_table(load_results(out))}\n\nResults: {out}")
    return 0


def _selector_factory(args: argparse.Namespace) -> Callable[[Catalog], ToolSelector]:
    if args.setup == "load-all":
        return LoadAll
    from switchboard.router import FastEmbedder, Router
    from switchboard.router.rerank import OnnxReranker
    from toolstorm.recall import setups, tool_info
    from toolstorm.runner.routed import Routed

    full = args.setup == "switchboard"
    if full and not OnnxReranker.found_in(args.reranker):
        raise SystemExit(f"no reranker in {args.reranker}: make one with train-reranker")
    setup = setups()["router" if full else "embedding-only"]
    embedder = FastEmbedder()
    reranker = OnnxReranker(args.reranker) if full else None

    def new_selector(catalog: Catalog) -> ToolSelector:
        tools = [tool_info(s) for s in catalog.tools]
        router = Router(tools, embedder, setup.config, setup.graph, setup.cards, reranker)
        return Routed(catalog, router, args.setup, search=full)

    return new_selector


def _client_factory(args: argparse.Namespace, slug: str):  # type: ignore[no-untyped-def]
    if args.model == "reference":
        return ReferenceClient
    live = None if args.replay else ClaudeClient(args.model, args.effort)
    cassette: ModelClient = Cassette(Path("recordings") / f"{slug}.jsonl", args.model, live)

    def client_for(_task: Task) -> ModelClient:
        return cassette

    return client_for


def _report(args: argparse.Namespace) -> int:
    print(summary_table([r for path in args.files for r in load_results(path)]))
    return 0


def _recall(args: argparse.Namespace) -> int:
    from switchboard.router import FastEmbedder
    from switchboard.router.rerank import OnnxReranker
    from toolstorm.recall import needs_table, recall_table

    found = OnnxReranker.found_in(args.reranker)
    if not found:
        print(f"no reranker in {args.reranker}: measuring without it (see train-reranker)")
    new_reranker = partial(OnnxReranker, args.reranker) if found else None
    embedder = FastEmbedder()
    if args.runs:
        reranker = new_reranker() if new_reranker else None
        print(needs_table(args.suite, args.tools, args.split, embedder, reranker))
        return 0
    print(recall_table(args.suite, args.tools, args.split, embedder, args.setups, new_reranker))
    return 0


def _train_reranker(args: argparse.Namespace) -> int:
    from switchboard.router import FastEmbedder
    from switchboard.router.train import ExampleMaker, train, train_selector
    from toolstorm.cards import load_cards
    from toolstorm.recall import HELD_OUT_SERVERS, tool_info

    embedder, cards = FastEmbedder(), load_cards()
    catalogs = [[tool_info(s) for s in build_catalog(1000, suite).tools] for suite in SUITES]
    makers = [ExampleMaker(tools, cards, embedder) for tools in catalogs]
    for model, work in (("selector", train_selector), ("reader", train)):
        if args.only in (None, model):
            for name, value in work(makers, args.out, HELD_OUT_SERVERS).items():
                print(f"{model}, average precision, {name}: {value:.3f}")
    return 0


def _cards(args: argparse.Namespace) -> int:
    import anthropic

    from toolstorm.cards import CardWriter, write_cards

    writer = CardWriter(anthropic.Anthropic(max_retries=5), args.budget_usd)
    missing = write_cards(args.suite, args.tools, writer, args.limit)
    print(f"{missing} cards missing, spent ${writer.spent_usd:.4f}")
    for problem, count in Counter(writer.problems).items():
        print(f"{count} x {problem}")
    return 1 if writer.problems else 0


def _serve(args: argparse.Namespace) -> int:
    from toolstorm.tools.server import serve_stdio

    task = next((t for s in CATALOG_OF for t in load_tasks(s) if t.id == args.task), None)
    if task is None:
        raise SystemExit(f"unknown task: {args.task}")
    asyncio.run(serve_stdio(Toolbox(task.new_world(), build_catalog(args.tools, args.suite))))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="toolstorm", description=__doc__)
    commands = parser.add_subparsers(required=True)

    verify = commands.add_parser("verify", help="check every task's checker")
    verify.set_defaults(run=_verify)

    stats = commands.add_parser("stats", help="show task and tool counts")
    stats.set_defaults(run=_stats)

    run = commands.add_parser("run", help="run an agent on the tasks")
    run.add_argument("--model", required=True, choices=["reference", *PRICES])
    run.add_argument(
        "--effort", default="medium", choices=["low", "medium", "high", "xhigh", "max"]
    )
    run.add_argument("--setup", default="load-all", choices=SETUPS, help="who picks the tools")
    run.add_argument("--tools", type=int, nargs="+", default=[50], metavar="N")
    run.add_argument("--split", choices=["dev", "test"], help="default: both")
    run.add_argument("--reranker", type=Path, default=RERANKER, help="folder of the model")
    run.add_argument("--seeds", type=int, default=1)
    run.add_argument("--limit", type=int, help="run only this many tasks")
    run.add_argument("--budget-usd", type=float, default=5.0, help="stop after spending this")
    run.add_argument("--replay", action="store_true", help="use recordings only, no API calls")
    run.add_argument("--out", type=Path)
    run.set_defaults(run=_run)

    report = commands.add_parser("report", help="summarize result files")
    report.add_argument("files", type=Path, nargs="+")
    report.set_defaults(run=_report)

    serve = commands.add_parser("serve", help="serve the tools over MCP (stdio)")
    serve.add_argument("--tools", type=int, default=50, metavar="N")
    serve.add_argument("--task", default="find-labeled-issues-01", help="task whose world to load")
    serve.set_defaults(run=_serve)

    recall = commands.add_parser("recall", help="measure the tool router, without a model")
    recall.add_argument("--tools", type=int, nargs="+", default=[1000], metavar="N")
    recall.add_argument("--split", default="dev", choices=["dev", "test"])
    recall.add_argument("--setups", nargs="+", metavar="NAME", help="default: all")
    recall.add_argument("--reranker", type=Path, default=RERANKER, help="folder of the model")
    recall.add_argument(
        "--runs",
        action="store_true",
        help="count tools that are missing when a run needs them; shown tools stay",
    )
    recall.set_defaults(run=_recall)

    train = commands.add_parser("train-reranker", help="train on the cards, best with a GPU")
    train.add_argument("--only", choices=["selector", "reader"], help="default: both")
    train.add_argument("--out", type=Path, default=RERANKER)
    train.set_defaults(run=_train_reranker)

    cards = commands.add_parser("cards", help="write the missing tool cards with Claude")
    cards.add_argument("--tools", type=int, default=1000, metavar="N")
    cards.add_argument("--limit", type=int, help="send only this many requests")
    cards.add_argument("--budget-usd", type=float, default=1.0, help="never spend more than this")
    cards.set_defaults(run=_cards)

    for command in (verify, run, recall):
        command.add_argument("--suite", default="core", choices=list(CATALOG_OF))
    for command in (stats, cards, serve):
        command.add_argument("--suite", default="core", choices=SUITES)

    args = parser.parse_args(argv)
    code: int = args.run(args)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
