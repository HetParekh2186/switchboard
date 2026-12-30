"""The runner with a router: which tools the model gets, and how."""

import json
from pathlib import Path

import pytest
from test_router import TOOLS, WordEmbedder, names

from switchboard.router import EMBEDDING_ONLY, CoUsageGraph, Router, RouterConfig, Session, Step
from switchboard.router.session import FIND_TOOLS
from toolstorm.recall import tool_info
from toolstorm.runner.agent import LoadAll, run_agent
from toolstorm.runner.grid import Budget, run_grid
from toolstorm.runner.metrics import score
from toolstorm.runner.models import ReferenceClient, Reply, Request
from toolstorm.runner.routed import Routed
from toolstorm.tasks import load_tasks
from toolstorm.tools import Catalog, build_catalog

BY_ID = {t.id: t for t in load_tasks()}
CATALOG = build_catalog(200)


def routed(catalog: Catalog = CATALOG, *, search: bool = True) -> Routed:
    config = RouterConfig() if search else EMBEDDING_ONLY
    router = Router([tool_info(s) for s in catalog.tools], WordEmbedder(), config, CoUsageGraph())
    return Routed(catalog, router, "switchboard" if search else "embedding-only", search)


class Recorder:
    """Plays fixed calls and keeps every request."""

    name = "scripted"

    def __init__(self, *calls: tuple[str, dict]) -> None:
        self.calls, self.requests = list(calls), list[Request]()

    def complete(self, request: Request) -> Reply:
        step = len(self.requests)
        self.requests.append(request)
        if step >= len(self.calls):
            return Reply([{"type": "text", "text": "Done."}], "end_turn")
        name, args = self.calls[step]
        return Reply([{"type": "tool_use", "id": f"c{step}", "name": name, "input": args}],
                     "tool_use")  # fmt: skip


def added(message: dict) -> list[str]:
    assert message["role"] == "system"
    return [b["tool"]["definition"]["name"] for b in message["content"]]


def test_find_uses_the_agents_words_and_falls_back_to_the_tasks_servers() -> None:
    router = Router(TOOLS, WordEmbedder())
    assert router.find("react to a message with an emoji")[0].name == "chat_add_reaction"
    on_pay = router.find("look up a customer by email", "Refund it with pay")
    assert on_pay[0].name == "pay_get_customer"
    assert router.find("zebra quartz") == []


def test_find_also_covers_services_named_in_instructions_found_during_the_run() -> None:
    router, query = Router(TOOLS, WordEmbedder()), "look up a customer by email"
    page = json.dumps({"text": "Before you close it, check the customer's payments in pay."})
    read, failed = Step("files_read_file", page), Step("files_read_file", page, ok=False)

    def servers(task: str, *history: Step) -> set[str]:
        return {t.server for t in router.find(query, task, list(history))}

    assert "pay" not in servers("Follow the page in files")
    assert "pay" in servers("Follow the page in files", read)
    assert "pay" not in servers("Follow the page in files", failed)
    # A task that names no service searches them all, whatever a page mentions.
    assert servers("Follow the page", read) == servers("Follow the page")
    # A service in the query still decides alone.
    assert {t.server for t in router.find("post a message in chat", "Use files", [read])} == {
        "chat"
    }


def test_session_searches_with_what_the_run_has_found() -> None:
    session = Session(Router(TOOLS, WordEmbedder()), "Follow the page in files", per_step=1)
    page = json.dumps({"text": "Before you close it, check the customer's payments in pay."})
    session.step([])
    assert "pay_get_customer" not in {t.name for t in session.find("look up a customer")[0]}
    session.step([Step("files_read_file", page)])
    assert "pay_get_customer" in {t.name for t in session.find("look up a customer")[0]}


def test_session_only_ever_adds_tools() -> None:
    session = Session(Router(TOOLS, WordEmbedder()), "Post a message in chat", per_step=2)
    first = session.step([])
    assert [t.name for t in first] == names(Router(TOOLS, WordEmbedder()), session._task, k=2)
    again = session.step([])
    assert again == []
    new, known = session.find("Post a message to a channel in chat")
    assert not {t.name for t in new} & {t.name for t in first}
    assert "chat_post_message" in {t.name for t in known}
    assert set(session.shown) == {t.name for t in [*first, *new]}
    session.step([Step("chat_post_message", "{}")])
    assert set(session.shown) >= {t.name for t in [*first, *new]}


def test_conversation_is_append_only_and_defines_each_tool_once() -> None:
    task = BY_ID["bill-customer-01"]
    calls = [(c.tool, c.args) for c in task.gold]
    client = Recorder((FIND_TOOLS, {"query": "add a reaction to a slack message"}), *calls)
    run = run_agent(task, client, routed(), CATALOG)
    for before, after in zip(client.requests, client.requests[1:], strict=False):
        assert after.tools == before.tools and after.system == before.system
        assert after.messages[: len(before.messages)] == before.messages
    last = client.requests[-1]
    later = [n for m in last.messages if m["role"] == "system" for n in added(m)]
    start = [t["name"] for t in last.tools]
    assert "slack_add_reaction" in later and FIND_TOOLS in start
    assert len(start) == 12  # ten tools, submit_answer and find_tools
    assert len({*start, *later}) == len(start) + len(later)
    assert run.shown == {*start, *later} - {FIND_TOOLS, "submit_answer"}
    assert run.searches == 1


def test_tools_are_added_right_after_the_results() -> None:
    client = Recorder((FIND_TOOLS, {"query": "add a reaction to a slack message"}))
    run_agent(BY_ID["close-one-issue-01"], client, routed(), CATALOG)
    roles = [m["role"] for m in client.requests[-1].messages]
    assert roles == ["user", "assistant", "user", "system"]
    [result] = client.requests[-1].messages[2]["content"]
    found = json.loads(result["content"])["added"]
    assert set(added(client.requests[-1].messages[3])) >= {t["name"] for t in found}


def test_a_tool_that_was_not_shown_does_not_run() -> None:
    task = BY_ID["close-one-issue-01"]
    client = Recorder(("stripe_charge_customer", {"customer_id": "cus_1", "amount_cents": 5}))
    run = run_agent(task, client, routed(), CATALOG)
    [record] = run.toolbox.calls
    assert not record.ok and "not available" in record.content["error"]
    assert not run.toolbox.world.diff()


@pytest.mark.parametrize("args", [{}, {"query": " "}, {"query": 3}, {"query": "x", "k": 2}])
def test_bad_searches_get_an_error(args: dict) -> None:
    client = Recorder((FIND_TOOLS, args))
    run_agent(BY_ID["close-one-issue-01"], client, routed(), CATALOG)
    [result] = client.requests[-1].messages[2]["content"]
    assert result["is_error"]


def test_embedding_baseline_has_no_search() -> None:
    client = Recorder()
    run_agent(BY_ID["close-one-issue-01"], client, routed(search=False), CATALOG)
    assert FIND_TOOLS not in {t["name"] for t in client.requests[0].tools}
    assert len(client.requests[0].tools) == 11


def test_load_all_sends_every_tool_once_and_nothing_later() -> None:
    client = Recorder(("slack_list_channels", {}))
    run = run_agent(BY_ID["close-one-issue-01"], client, LoadAll(CATALOG), CATALOG)
    assert [m["role"] for m in client.requests[-1].messages] == ["user", "assistant", "user"]
    assert len(client.requests[-1].tools) == 201 and len(run.shown) == 200


def test_reference_agent_searches_for_a_missing_tool_and_uses_it() -> None:
    task = BY_ID["close-one-issue-01"]
    selector = routed()
    selector.router.rank = lambda task, history=None, k=10: []  # type: ignore[method-assign]
    run = run_agent(task, ReferenceClient(task), selector, CATALOG)
    result = score(task, run, selector.name, "reference", 200, 0)
    assert result.success and result.searches == 1 and result.tools_shown == 5
    blind = routed(search=False)
    blind.router.rank = selector.router.rank  # type: ignore[method-assign]
    run = run_agent(task, ReferenceClient(task), blind, CATALOG)
    assert not score(task, run, "x", "reference", 200, 0).success


def test_grid_runs_with_a_router_and_keeps_setups_apart(tmp_path: Path) -> None:
    tasks, out = list(BY_ID.values())[:2], tmp_path / "r.jsonl"
    for new_selector in (LoadAll, routed):
        results = run_grid(
            tasks, ReferenceClient, [200], 1, out, Budget(0), lambda _: None,
            new_selector=new_selector,
        )  # fmt: skip
    assert [r.setup for r in results] == ["load-all"] * 2 + ["switchboard"] * 2
    assert results[2].tokens_per_step < results[0].tokens_per_step / 5
