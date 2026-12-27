from pathlib import Path

import pytest

from toolstorm.runner.agent import LoadAll, run_agent
from toolstorm.runner.grid import Budget, load_results, pick_tasks, run_grid
from toolstorm.runner.metrics import align, mean_ci, score, summary_table
from toolstorm.runner.models import (
    Cassette,
    CassetteMiss,
    ReferenceClient,
    Reply,
    Request,
    Usage,
    cost_usd,
)
from toolstorm.tasks import load_tasks
from toolstorm.tools import build_catalog

TASKS = load_tasks()
BY_ID = {t.id: t for t in TASKS}


class Scripted:
    """Calls the given tools in order, then stops."""

    name = "claude-opus-5-6"

    def __init__(self, *calls: tuple[str, dict], stop: str = "end_turn") -> None:
        self.calls, self.stop, self.requests = list(calls), stop, 0

    def complete(self, request: Request) -> Reply:
        step, self.requests = self.requests, self.requests + 1
        if step >= len(self.calls):
            return Reply([{"type": "text", "text": "Done."}], self.stop, Usage(input=1000))
        name, args = self.calls[step]
        block = {"type": "tool_use", "id": f"c{step}", "name": name, "input": args}
        return Reply([block], "tool_use", Usage(input=1000, output=100))


def run_scripted(task_id: str, client: Scripted, size: int = 1000):
    task, catalog = BY_ID[task_id], build_catalog(size)
    run = run_agent(task, client, LoadAll(catalog), catalog)
    return score(task, run, "load-all", client.name, size, 0)


def test_reference_agent_scores_perfectly(tmp_path: Path) -> None:
    results = run_grid(
        TASKS, ReferenceClient, [1000], 1, tmp_path / "r.jsonl", Budget(0), lambda _: None
    )
    assert len(results) == 200
    assert all(r.success and r.selection == 1 and r.arguments == 1 for r in results)
    assert not any(r.wrong_tool_calls or r.duplicate_effects for r in results)


def test_lookalike_call_fails_and_is_counted() -> None:
    gold = BY_ID["close-one-issue-01"].gold[0]
    wrong = next(
        t.name
        for t in build_catalog(1000).tools
        if t.canonical == gold.tool and not t.is_correct_form
    )
    result = run_scripted("close-one-issue-01", Scripted((wrong, gold.args)))
    assert (result.success, result.selection, result.wrong_tool_calls) == (False, 0, 1)
    assert result.arguments is None


def test_duplicate_side_effect_is_counted_and_fails() -> None:
    gold = BY_ID["post-to-channel-01"].gold[0]
    result = run_scripted(
        "post-to-channel-01", Scripted((gold.tool, gold.args), (gold.tool, gold.args))
    )
    assert (result.success, result.duplicate_effects) == (False, 1)


def test_early_stop_is_not_a_success() -> None:
    gold = BY_ID["close-one-issue-01"].gold[0]
    result = run_scripted("close-one-issue-01", Scripted((gold.tool, gold.args), stop="refusal"))
    assert not result.success and result.failure == "run ended with refusal"


def test_step_limit_ends_a_looping_run() -> None:
    client = Scripted(*[("slack_list_channels", {})] * 100)
    assert run_scripted("close-one-issue-01", client).status == "step_limit"


def test_grid_resumes_and_stops_on_budget(tmp_path: Path) -> None:
    out, tasks = tmp_path / "r.jsonl", TASKS[:3]
    one_reply = cost_usd("claude-opus-5-6", Usage(input=1000))
    first = run_grid(
        tasks, lambda t: Scripted(), [50], 1, out, Budget(one_reply * 1.5), lambda _: None
    )
    assert len(first) == 1  # the second run crossed the limit and was dropped
    client = Scripted()
    assert len(run_grid(tasks, lambda t: client, [50], 1, out, Budget(1), lambda _: None)) == 3
    assert client.requests == 2
    assert len(load_results(out)) == 3


def test_cassette_records_then_replays_without_the_model(tmp_path: Path) -> None:
    path, request = tmp_path / "c.jsonl", Request("s", [], [{"role": "user", "content": "hi"}])
    inner = Scripted()
    reply = Cassette(path, "m", inner).complete(request)
    replay = Cassette(path, "m")
    assert replay.complete(request) == reply
    assert inner.requests == 1
    with pytest.raises(CassetteMiss):
        replay.complete(Request("s", [], [{"role": "user", "content": "hi"}], seed=1))


def test_pick_tasks_spreads_over_templates() -> None:
    picked = pick_tasks(TASKS, 32)
    assert len({t.template for t in picked}) == 32


def test_align_finds_the_longest_match() -> None:
    assert align(["a", "b", "c"], ["x", "a", None, "c"]) == [(0, 1), (2, 3)]


def test_cost_uses_cache_prices() -> None:
    usage = Usage(input=1_000_000, output=1_000_000, cache_read=1_000_000, cache_write=1_000_000)
    assert cost_usd("claude-opus-5-6", usage) == pytest.approx(4 + 20 + 0.2 + 5)
    assert cost_usd("claude-haiku-5-5", Usage(input=200_000)) == pytest.approx(0.1)


def test_confidence_interval_brackets_the_mean(tmp_path: Path) -> None:
    good = run_scripted("post-to-channel-01", Scripted(), 50)
    gold = BY_ID["close-one-issue-01"].gold[0]
    bad = run_scripted("close-one-issue-01", Scripted((gold.tool, gold.args)), 50)
    mean, low, high = mean_ci([good, bad], lambda r: float(r.success))
    assert (mean, low, high) == (0.5, 0.0, 1.0)
    assert "| load-all | claude-opus-5-6 | 50 | all | 2 | 0.5 [0, 1]" in summary_table([good, bad])
