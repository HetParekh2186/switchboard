"""Steps are credited by what a call does, so these pin what counts as the same."""

from toolstorm.runner.metrics import credit
from toolstorm.tasks import Task, load_tasks
from toolstorm.tasks.spec import replay
from toolstorm.tools.catalog import Catalog, all_tools
from toolstorm.tools.toolbox import Toolbox

CORE = Catalog(tuple(all_tools()))
HARD = Catalog(tuple(all_tools("hard")))
TASKS = {t.id: t for t in [*load_tasks(), *load_tasks("hard")]}


def made(task: Task, *calls: tuple[str, dict], catalog: Catalog = CORE) -> tuple[int, int, int]:
    box = Toolbox(task.new_world(), catalog)
    for name, args in calls:
        box.call(name, args)
    result = credit(task, box.calls, catalog)
    return result.steps, result.right_tool, result.right_arguments


def gold_calls(task: Task) -> list[tuple[str, dict]]:
    box = Toolbox(task.new_world(), CORE)
    return [(r.name, r.args) for r in replay(list(enumerate(task.gold)), box)]


def test_order_does_not_matter() -> None:
    task = TASKS["triage-all-issues-01"]
    steps, tool, args = made(task, *reversed(gold_calls(task)))
    assert steps == tool == args == 40


def test_spelled_out_defaults_and_own_wording_are_right() -> None:
    calls = gold_calls(TASKS["bump-version-pr-01"])
    calls[0][1]["from_branch"] = "main"
    calls[1][1].update(content=calls[1][1]["content"].strip(), message="Another message")
    calls[2][1].update(base="main", body="Details")
    assert made(TASKS["bump-version-pr-01"], *calls) == (4, 4, 4)


def test_list_order_and_equivalent_filters_are_right() -> None:
    event = gold_calls(TASKS["email-to-event-01"])
    event[-1][1]["attendees"].reverse()
    assert made(TASKS["email-to-event-01"], *event) == (1, 1, 1)
    task = TASKS["enable-flag-01"]
    calls = gold_calls(task)
    rows = task.initial.fixture["database"]["rows"].values()
    flag = next(r for r in rows if r.get("name") == calls[1][1]["where"]["name"])
    calls[1][1]["where"] = {"id": flag["id"]}
    assert made(task, *calls) == (2, 2, 2)


def test_another_tool_with_the_same_effect_is_right() -> None:
    task = TASKS["migrate-service-configs-01"]
    line = next(c for c in gold_calls(task) if c[0] == "filesystem_write_file")[1]["content"]
    line = line.rstrip().rsplit("\n", 1)[1]
    paths = [c[1]["path"] for c in gold_calls(task) if c[0] == "filesystem_write_file"]
    appends = [("filesystem_append_file", {"path": p, "content": line}) for p in paths]
    assert made(task, *appends) == (12, 12, 12)


def test_one_call_can_do_several_steps_but_not_more_than_the_task() -> None:
    task = TASKS["dunning-run-01"]
    rest = [c for c in gold_calls(task) if c[0] != "postgres_update_rows"]
    update = next(a for n, a in gold_calls(task) if n == "postgres_update_rows")
    batch = {**update, "where": {}}
    assert made(task, *rest, ("postgres_update_rows", batch)) == (12, 12, 12)
    one_row = TASKS["change-plan-01"]
    [(name, args)] = gold_calls(one_row)
    assert made(one_row, (name, {**args, "where": {}})) == (1, 1, 0)


def test_wrong_arguments_keep_the_tool_credit_only() -> None:
    task = TASKS["partial-refund-01"]
    [(name, args)] = gold_calls(task)
    assert made(task, (name, {**args, "amount_cents": args["amount_cents"] + 1})) == (1, 1, 0)


def test_skipped_and_repeated_steps_are_not_credited_twice() -> None:
    task = TASKS["cancel-and-notify-01"]
    calls = gold_calls(task)
    messages = [c for c in calls if c[0] == "slack_send_direct_message"]
    assert made(task, calls[1], messages[0], messages[0], messages[0]) == (4, 4, 2)


def test_near_miss_counts_only_when_it_does_the_real_thing() -> None:
    task = TASKS["partial-refund-01"]
    [(_, args)] = gold_calls(task)
    dollars = {"payment_id": args["payment_id"], "amount": args["amount_cents"] / 100}
    assert made(task, ("stripe_issue_refund", dollars), catalog=HARD) == (1, 1, 1)
    cents = {**dollars, "amount": args["amount_cents"]}
    assert made(task, ("stripe_issue_refund", cents), catalog=HARD) == (1, 0, 0)
