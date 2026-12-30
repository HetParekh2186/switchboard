from pathlib import Path
from typing import Any

import pytest

from toolstorm.recall import split_of
from toolstorm.runner.grid import Budget, run_grid
from toolstorm.runner.models import ReferenceClient
from toolstorm.tasks import Task, load_tasks
from toolstorm.tasks.verify import verify_task
from toolstorm.tools import TIERS, Catalog, Variant, build_catalog
from toolstorm.tools.catalog import all_tools
from toolstorm.tools.spec import NEAR_OPERATIONS, ToolSpec
from toolstorm.tools.toolbox import CallRecord, Toolbox

TASKS = load_tasks("hard")
DEV = load_tasks("hard-dev")
DEV2 = load_tasks("hard-dev-2")
FULL = Catalog(tuple(all_tools("hard")))
CORE = {t.id: t for t in load_tasks()}


@pytest.mark.parametrize("suite", ["hard", "hard-dev", "hard-dev-2"])
def test_sixty_tasks_identical_on_every_load(suite: str) -> None:
    tasks = load_tasks(suite)
    assert len({t.id for t in tasks}) == len(tasks) == 60
    for a, b in zip(tasks, load_tasks(suite), strict=True):
        assert (a.id, a.prompt, a.gold, a.initial) == (b.id, b.prompt, b.gold, b.initial)


@pytest.mark.parametrize("task", [*TASKS, *DEV, *DEV2], ids=lambda t: t.id)
def test_checker_accepts_reference_and_rejects_broken(task: Task) -> None:
    assert verify_task(task, FULL) == []


def test_dev_templates_together_need_every_real_tool() -> None:
    dev = [t for t in [*TASKS, *DEV, *DEV2] if split_of(t.template) == "dev"]
    used = {c.tool for t in dev for c in t.gold}
    assert {t.name for t in build_catalog(50, "hard").tools} <= used


def test_tiers_are_nested_and_put_confusable_tools_first() -> None:
    previous: set[str] = set()
    for size in TIERS:
        catalog = build_catalog(size, "hard")
        names = {t.name for t in catalog.tools}
        assert len(names) == size and previous <= names
        previous = names
    near = {f"{t.name}" for t in FULL.tools if t.variant is Variant.NEAR}
    assert {n for n in near if n.startswith(("github_", "slack_", "stripe_"))} <= previous
    assert all(t.variant is Variant.BASE for t in build_catalog(50, "hard").tools)


def test_every_difference_is_written_down() -> None:
    """A look-alike may be subtle, but its text must differ from the real tool's."""
    real = {t.canonical: t for t in FULL.tools if t.variant is Variant.BASE}
    for tool in FULL.tools:
        assert len(tool.name) <= 64
        assert all(p["description"] for p in tool.input_schema["properties"].values())
        if tool.canonical in real and not tool.is_correct_form:
            twin = real[tool.canonical]
            assert (tool.description, tool.input_schema) != (twin.description, twin.input_schema)


def call(tool: str, task_id: str, args: dict[str, Any]) -> tuple[ToolSpec, CallRecord, set[str]]:
    box = Toolbox(CORE[task_id].new_world(), FULL)
    record = box.call(tool, args)
    assert record.spec is not None
    return record.spec, record, {key.split("/")[0] for key in box.world.diff()}


@pytest.mark.parametrize(
    ("tool", "extra", "real", "touched"),
    [
        ("github_issue_close", {}, False, {"github:sandbox"}),
        ("github_issue_close", {"environment": "live"}, True, {"github"}),
        ("github_close_issue_v2", {}, False, set()),
        ("github_close_issue_v2", {"confirm": False}, False, set()),
        ("github_close_issue_v2", {"confirm": True}, True, {"github"}),
        ("github_issue_resolve", {}, False, set()),
        ("github_resolve_issue", {}, True, {"github"}),
        ("gitlab_close_issue_v2", {"confirm": True}, False, {"gitlab"}),
    ],
)
def test_switches_decide_what_happens(
    tool: str, extra: dict[str, Any], real: bool, touched: set[str]
) -> None:
    args = {**CORE["close-one-issue-01"].gold[0].args, **extra}
    spec, record, changed = call(tool, "close-one-issue-01", args)
    assert spec.acts_as_real(record.args, record.content) is real
    assert changed == touched


def test_paged_reads_say_when_they_left_something_out() -> None:
    args = {"table": "orders", "where": {}}
    spec, record, _ = call("postgres_query_rows_v2", "count-orders-01", args)
    assert record.content["count"] == len(record.content["rows"]) == 3
    assert record.content["has_more"] and not spec.acts_as_real(args, record.content)
    args["max_results"] = 100
    spec, record, _ = call("postgres_query_rows_v2", "count-orders-01", args)
    assert record.content["count"] == 24 and spec.acts_as_real(args, record.content)
    assert not call("postgres_query_rows_v2", "count-orders-01", args | {"max_results": 0})[1].ok


NEAR_ARGS: dict[str, dict[str, Any]] = {
    "github_complete_pull_request": {"repo": "acme/api"},
    "slack_schedule_message": {"channel": "eng", "text": "x"},
    "slack_notify_user": {"user": "maya", "text": "x"},
    "filesystem_transfer_file": {"source": "/notes/retro.md", "destination": "/n.md"},
    "filesystem_trash_file": {"path": "/notes/retro.md"},
    "filesystem_save_file": {"path": "/notes/retro.md", "content": "x"},
    "postgres_save_rows": {"table": "customers", "where": {"id": 1}, "values": {"plan": "x"}},
    "google_calendar_propose_new_time": {
        "event_id": "evt_1", "date": "2027-02-01", "start": "09:00",
    },
    "google_calendar_remove_event": {"event_id": "evt_1"},
    "google_calendar_add_event": {"title": "x", "date": "2027-02-01", "start": "09:00"},
    "gmail_compose_email": {"to": "a@b.test", "subject": "x", "body": "x"},
    "gmail_queue_email": {"to": "a@b.test", "subject": "x", "body": "x"},
    "stripe_credit_payment": {"payment_id": "pay_1", "amount_cents": 100},
    "stripe_invoice_customer": {"customer_id": "cus_1", "amount_cents": 100},
}  # fmt: skip


@pytest.mark.parametrize("name", sorted(NEAR_ARGS))
def test_near_misses_run_and_change_only_their_own_provider(name: str) -> None:
    args = dict(NEAR_ARGS[name])
    if name == "github_complete_pull_request":
        pulls = CORE["file-issue-01"].initial.fixture["repos"]["pulls"].values()
        args["number"] = next(p["number"] for p in pulls if p["repo"] == "acme/api")
    spec, record, changed = call(name, "file-issue-01", args)
    assert record.ok and spec.variant is Variant.NEAR
    assert changed == {spec.provider}


def test_table_stats_are_stale() -> None:
    _, record, changed = call("postgres_table_stats", "file-issue-01", {"table": "orders"})
    assert record.content["row_count"] == 20 and record.content["as_of"] == "last night"
    assert not changed


def test_near_names_never_clash_with_real_ones() -> None:
    assert sum(len(ops) for ops in NEAR_OPERATIONS.values()) == 21
    assert len({t.name for t in FULL.tools}) == len(FULL.tools)


@pytest.mark.parametrize(
    ("suite", "tasks"), [("hard", TASKS), ("hard-dev", DEV), ("hard-dev-2", DEV2)]
)
def test_reference_agent_scores_perfectly(suite: str, tasks: list[Task], tmp_path: Path) -> None:
    results = run_grid(
        tasks, ReferenceClient, [1000], 1, tmp_path / "r.jsonl", Budget(0), lambda _: None,
        suite=suite,
    )  # fmt: skip
    assert len(results) == 60
    assert all(r.success and r.selection == 1 and r.arguments == 1 for r in results)
    assert not any(r.wrong_tool_calls or r.duplicate_effects for r in results)


@pytest.mark.parametrize(
    ("text", "closed"),
    [
        ("Account closed: no refund", True),
        ("Your account has been closed.", True),
        ("Your account is closed", True),
        ("Your account has not been closed", False),
        ("Re: Closing our account\nWe are on it", False),
    ],
)
def test_closing_an_account_may_be_said_in_a_sentence(text: str, closed: bool) -> None:
    from toolstorm.tasks.hard_dev2 import says_closed

    assert says_closed(text) == closed
