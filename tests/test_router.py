import ast
import zlib
from pathlib import Path

import numpy as np

import switchboard
from switchboard.router import CoUsageGraph, Router, RouterConfig, Step, ToolInfo
from switchboard.router.cards import ToolCard, card_key
from switchboard.router.families import counterparts, families
from switchboard.router.lookups import follow_ups, lookups
from switchboard.router.router import instructions, parts
from switchboard.router.search import BM25, Scores, reciprocal_ranks
from switchboard.router.tools import words
from toolstorm.recall import (
    measure,
    moments,
    needs,
    needs_table,
    recall_table,
    split_of,
    tool_info,
)
from toolstorm.tasks import load_tasks
from toolstorm.tools import build_catalog


class WordEmbedder:
    """Stands in for the real model: texts are close if they share words."""

    def embed(self, texts: list[str]) -> Scores:
        rows = np.zeros((len(texts), 512), dtype=np.float32)
        for row, text in zip(rows, texts, strict=True):
            for word in words(text):
                row[zlib.crc32(word.encode()) % 512] += 1
        return rows / np.maximum(np.linalg.norm(rows, axis=1, keepdims=True), 1e-9)


def tool(name: str, description: str, *params: str, read_only: bool = False) -> ToolInfo:
    schema = {
        "type": "object",
        "properties": {p: {"type": "string"} for p in params},
        "required": [p for p in params if p.endswith("_id")],
    }
    return ToolInfo(name, description, schema, name.split("_")[0], read_only)


TOOLS = [
    tool("pay_refund_payment", "Refund a payment.", "payment_id"),
    tool("pay_refund_payment_v2", "Refund a payment.", "payment_id", "confirm"),
    tool("pay_list_payments", "List the payments.", "customer_id", read_only=True),
    tool("pay_get_customer", "Look up a customer by email.", "email", read_only=True),
    tool("chat_post_message", "Post a message to a channel.", "channel", "text"),
    tool("chat_add_reaction", "React to a message with an emoji.", "message_id"),
    tool("files_read_file", "Read a file.", "path", read_only=True),
]


def names(router: Router, task: str, history: list[Step] | None = None, k: int = 10) -> list[str]:
    return [t.name for t in router.rank(task, history, k)]


def test_the_runtime_never_imports_the_benchmark() -> None:
    for path in Path(switchboard.__path__[0]).rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            modules = [a.name for a in node.names] if isinstance(node, ast.Import) else []
            modules += [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            assert not any(m.startswith("toolstorm") for m in modules), path


def test_the_router_sees_only_what_mcp_publishes() -> None:
    fields = set(ToolInfo.__dataclass_fields__)
    assert fields == {"name", "description", "input_schema", "server", "read_only"}


def test_request_is_split_into_sentences_and_clauses() -> None:
    found = parts("Close the old issue, and post the link in chat. Then stop.")
    assert "Close the old issue" in found and "post the link in chat." in " ".join(found)
    assert "Then stop." in found and "stop" not in found
    assert "Close the old issue, and post the link in chat. Then stop." not in found
    assert parts("Stop") == ["Stop"]


def test_instructions_are_prose_only() -> None:
    page = "Open an issue for each customer that owes more than the limit."
    assert instructions(f'{{"path": "/a.md", "content": "{page}"}}') == [page]
    assert instructions('{"rows": [{"id": 1, "name": "Globex"}]}') == []
    assert instructions(page) == [page]


def test_versions_of_a_tool_form_a_family_with_the_plainest_first() -> None:
    place, plainest = families(TOOLS, WordEmbedder())
    assert place == [0, 1, 0, 0, 0, 0, 0]
    assert plainest == [0, 0, 2, 3, 4, 5, 6]


def test_versions_of_a_used_tool_come_last() -> None:
    history = [Step("pay_refund_payment_v2", "{}")]
    shown = names(Router(TOOLS, WordEmbedder()), "Refund the payment with pay", history)
    assert shown[0] == "pay_refund_payment_v2"
    assert shown.index("pay_refund_payment") > shown.index("pay_list_payments")


def test_a_listing_brings_in_the_tool_that_reads_its_entries() -> None:
    tools = [
        tool("mail_search_emails", "Search emails.", "text", read_only=True),
        tool("mail_read_email", "Read one email.", "email_id", read_only=True),
        tool("mail_archive_email", "Archive an email.", "email_id"),
    ]
    found = follow_ups(tools, lookups(tools))
    assert found == [[1], [], []]
    with_bonus, without = (
        Router(tools, WordEmbedder(), RouterConfig(follow_up=bonus))._score(
            "Archive the emails in mail", [Step("mail_search_emails", "{}")]
        )
        for bonus in (0.3, 0.0)
    )
    assert np.allclose(with_bonus - without, [0, 0.3, 0])


def test_lookups_follow_the_ids_a_tool_requires() -> None:
    found = lookups(TOOLS)
    assert found[0] == [2]  # refund_payment needs a payment_id
    assert found[2] == [3]  # list_payments needs a customer_id
    assert found[4] == []


def test_unmentioned_lookups_are_shown() -> None:
    task = "Refund the payment with pay and post a message in chat."
    shown = names(Router(TOOLS, WordEmbedder()), task, k=5)
    assert {"pay_refund_payment", "pay_list_payments", "pay_get_customer"} <= set(shown)


def test_named_servers_come_before_all_others() -> None:
    shown = names(Router(TOOLS, WordEmbedder()), "Post a message in chat", k=2)
    assert all(n.startswith("chat_") for n in shown)


def test_instructions_in_a_result_bring_in_their_tools() -> None:
    page = "If the balance is too high then refund the payment with pay right away."
    history = [Step("files_read_file", f'{{"content": "{page}"}}')]
    task = "Follow the steps in the files folder"
    assert "pay_refund_payment" in names(Router(TOOLS, WordEmbedder()), task, history, 5)
    off = Router(TOOLS, WordEmbedder(), RouterConfig(results=False))
    assert "pay_refund_payment" not in names(off, task, history, 1)


def test_used_tools_stay_and_failed_ones_do_not() -> None:
    task = "Post a message in chat"
    worked = names(Router(TOOLS, WordEmbedder()), task, [Step("files_read_file", "{}")], 3)
    failed = names(Router(TOOLS, WordEmbedder()), task, [Step("files_read_file", "", False)], 2)
    assert "files_read_file" in worked and "files_read_file" not in failed


def test_graph_boosts_what_followed_before() -> None:
    graph = CoUsageGraph([["a", "a", "b"], ["a", "b"], ["a", "c"]])
    assert graph.after("a") == {"b": 0.5, "c": 0.25}
    assert graph.after("never") == {}


def test_order_of_the_catalog_does_not_matter() -> None:
    task = "Refund the payment with pay"
    forward = Router(TOOLS, WordEmbedder())._score(task, [])
    backward = Router(TOOLS[::-1], WordEmbedder())._score(task, [])
    assert np.allclose(forward, backward[::-1])


def test_ties_share_a_rank_and_uncounted_tools_take_none() -> None:
    counted = np.array([True, False, True, True])
    ranks = reciprocal_ranks(np.array([3.0, 3.0, 3.0, 1.0]), counted)
    assert ranks[0] == ranks[1] == ranks[2] == 1
    assert np.isclose(ranks[3], 4 / 6)


def test_bm25_prefers_rare_words_and_ignores_unknown_ones() -> None:
    index = BM25(["open an issue", "open a file", "open a branch"])
    assert index.scores("open the branch").argmax() == 2
    assert not index.scores("zebra").any()


def test_splits_share_no_template() -> None:
    tasks = [t for s in ("core", "hard") for t in load_tasks(s)]
    dev = {t.template for t in tasks if split_of(t.template) == "dev"}
    test = {t.template for t in tasks if split_of(t.template) == "test"}
    assert not dev & test and len(dev) == len(test) == 22


def test_extra_hard_templates_are_for_dev_and_unknown_to_the_graph() -> None:
    extra = [t for s in ("hard-dev", "hard-dev-2") for t in load_tasks(s)]
    others = {t.template for s in ("core", "hard") for t in load_tasks(s)}
    assert {split_of(t.template) for t in extra} == {"dev"}
    assert not {t.template for t in extra} & others


def test_moments_carry_the_history_so_far() -> None:
    task = next(t for t in load_tasks() if t.id == "find-labeled-issues-01")
    [only] = moments(task)  # submitting the answer is not a routing decision
    assert only.history == () and only.first_use


def test_showing_every_tool_gives_full_recall() -> None:
    catalog = build_catalog(50)
    router = Router([tool_info(s) for s in catalog.tools], WordEmbedder())
    router.rank = lambda task, history=None, k=10: router.tools  # type: ignore[method-assign]
    started: list[int] = []
    result = measure(load_tasks()[:5], catalog, router, lambda: started.append(1))
    assert len(started) == 5
    assert (result.steps, result.first_uses, result.tasks, result.lookalikes) == (1, 1, 1, 0)


def test_table_has_a_row_per_setup_and_size() -> None:
    names = ["embedding-only", "router"]
    table = recall_table("hard", [50], "dev", WordEmbedder(), names)
    assert [row.split(" | ")[0] for row in table.splitlines()[2:]] == [f"| {n}" for n in names]


def test_missing_tools_are_counted_once_and_searched_for() -> None:
    task = next(t for t in load_tasks() if len({c.tool for c in t.gold}) > 2)
    catalog = build_catalog(1000)
    router = Router([tool_info(s) for s in catalog.tools], WordEmbedder())
    firsts = [m.tool for m in moments(task) if m.first_use]

    router.rank = lambda task, history=None, k=10: []  # type: ignore[method-assign]
    none, shown = needs(task, catalog, router)
    assert [n.tool for n in none] == firsts and shown == len(firsts)
    assert not any(n.on_hand or n.tempting for n in none)
    assert any(n.found[0] for n in none)

    router.rank = lambda task, history=None, k=10: router.tools  # type: ignore[method-assign]
    every, shown = needs(task, catalog, router)
    assert all(n.on_hand and all(n.found) for n in every) and shown == 1000


def test_a_look_alike_shown_in_place_of_the_right_tool_is_noticed() -> None:
    task = next(t for t in load_tasks("hard-dev-2") if t.template == "free-up-a-day")
    catalog = build_catalog(1000, "hard")
    router = Router([tool_info(s) for s in catalog.tools], WordEmbedder())
    alike = [t for t in router.tools if t.name == "slack_notify_user"]
    router.rank = lambda task, history=None, k=10: alike  # type: ignore[method-assign]
    tempted = {n.tool for n in needs(task, catalog, router)[0] if n.tempting}
    assert "slack_post_message" in tempted
    assert all(t.startswith("slack_") for t in tempted)


def test_misses_are_listed_for_dev_templates_only() -> None:
    assert "\n- 200 tools, " in needs_table("hard", [200], "dev", WordEmbedder())
    held_out = needs_table("hard", [200], "test", WordEmbedder())
    assert len(held_out.splitlines()) == 3


def test_example_requests_bring_in_tools_described_in_other_words() -> None:
    card = ToolCard("Reacts.", "", "", ("cheer on yesterday announcement",))
    task = "cheer on yesterday announcement"
    config = RouterConfig(sticky=0, read_first=0, card_requests=3)
    with_cards = Router(TOOLS, WordEmbedder(), config, cards={card_key(TOOLS[5]): card})
    assert names(with_cards, task)[0] == "chat_add_reaction"
    assert names(Router(TOOLS, WordEmbedder(), config), task)[0] != "chat_add_reaction"


def test_counterparts_are_plainer_tools_for_the_same_kind_of_thing() -> None:
    tools = [
        tool("chat_schedule_message", "Send it at a set time.", "channel_id", "text", "send_at"),
        tool("chat_post_message", "Post a message.", "channel_id", "text"),
        tool("chat_post_message_v2", "Post a message.", "channel_id", "text", "confirm"),
        tool("chat_archive_message", "Archive a message.", "message_id"),
        tool("chat_read_message", "Read it.", "channel_id", read_only=True),
        tool("chat_rename_channel", "Rename a channel.", "channel_id"),
        tool("mail_post_message", "Post a message.", "channel_id"),
    ]
    found = counterparts(tools, families(tools, WordEmbedder())[0])
    assert [[tools[i].name for i in f] for f in found] == [
        ["chat_post_message"], [], [], [], [], [], []
    ]  # fmt: skip


def test_the_plain_counterpart_is_shown_next_to_a_special_tool() -> None:
    tools = [
        *TOOLS,
        tool("chat_schedule_note", "Put a note in chat at a set time.", "room_id", "send_at"),
        tool("chat_put_file", "Put a file in chat.", "file_id"),
        tool("chat_pin_note", "Fasten it.", "room_id"),
    ]
    task = "Put a file in chat. Put a note in chat at noon."
    off = names(Router(tools, WordEmbedder(), RouterConfig(counterparts=False)), task)
    on = names(Router(tools, WordEmbedder()), task)
    assert off.index("chat_pin_note") > off.index("chat_schedule_note") + 1
    assert on.index("chat_pin_note") == on.index("chat_schedule_note") + 1
    assert sorted(on) == sorted(off)
    assert [n for n in on if n != "chat_pin_note"] == [n for n in off if n != "chat_pin_note"]
