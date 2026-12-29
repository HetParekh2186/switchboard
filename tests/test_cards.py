import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from switchboard.router.cards import batches, card_key
from toolstorm.cards import CardWriter, load_cards, write_cards
from toolstorm.recall import tool_info
from toolstorm.tools import build_catalog

TOOLS = [tool_info(s) for s in build_catalog(50).tools]


class FakeClient:
    """Answers every batch with one card per tool, except the ids in ``skip``."""

    def __init__(self, stop: str = "end_turn", skip: tuple[int, ...] = ()) -> None:
        self.messages, self.stop, self.skip = self, stop, skip
        self.prompts: list[str] = []

    def create(self, **request: Any) -> Any:
        prompt = request["messages"][0]["content"]
        self.prompts.append(prompt)
        count = prompt.count('{"id": ')
        cards = [
            {
                "id": i,
                "description": "Does it.",
                "use_when": "a",
                "avoid_when": "b",
                "requests": ["do it"],
            }
            for i in range(count)
            if i not in self.skip
        ]
        block = SimpleNamespace(type="text", text=json.dumps({"cards": cards}))
        usage = SimpleNamespace(input_tokens=1000, output_tokens=1000)
        return SimpleNamespace(content=[block], stop_reason=self.stop, usage=usage)


def test_batches_hold_one_server_and_cover_every_tool() -> None:
    found = batches(TOOLS, set())
    assert sorted(t.name for b in found for t in b.tools) == sorted(t.name for t in TOOLS)
    assert all(len({t.server for t in b.tools}) == 1 and len(b.tools) <= 8 for b in found)
    assert batches(TOOLS, {card_key(t) for t in TOOLS}) == []


def test_prompt_never_reveals_benchmark_labels() -> None:
    for batch in batches([tool_info(s) for s in build_catalog(1000, "hard").tools], set()):
        shown = [json.loads(x) for x in batch.prompt.splitlines() if x.startswith("{")]
        keys = {"id", "name", "description", "parameters", "required", "read_only"}
        assert all(set(s) == keys for s in shown)


def test_a_changed_definition_needs_a_new_card() -> None:
    [first, second] = [s for s in build_catalog(1000, "hard").tools][:2]
    assert card_key(tool_info(first)) == card_key(tool_info(first))
    assert card_key(tool_info(first)) != card_key(tool_info(second))


def test_cards_are_saved_and_not_written_twice(tmp_path: Path) -> None:
    path, client = tmp_path / "cards.jsonl", FakeClient()
    assert write_cards("core", 50, CardWriter(client, 1.0, path)) == 0
    assert len(load_cards(path)) == 50
    sent = len(client.prompts)
    assert write_cards("core", 50, CardWriter(client, 1.0, path)) == 0
    assert len(client.prompts) == sent


def test_missing_cards_are_retried(tmp_path: Path) -> None:
    path = tmp_path / "cards.jsonl"
    writer = CardWriter(FakeClient(skip=(0,)), 1.0, path)
    assert write_cards("core", 50, writer) > 0 and writer.problems
    assert write_cards("core", 50, CardWriter(FakeClient(), 1.0, path)) == 0


def test_stopped_replies_are_dropped_but_paid_for(tmp_path: Path) -> None:
    writer = CardWriter(FakeClient(stop="max_tokens"), 1.0, tmp_path / "cards.jsonl")
    assert write_cards("core", 50, writer) == 50
    assert writer.spent_usd > 0


def test_budget_is_never_exceeded_even_in_parallel(tmp_path: Path) -> None:
    client = FakeClient()
    writer = CardWriter(client, 0.01, tmp_path / "cards.jsonl")
    assert write_cards("core", 1000, writer) > 0
    assert 0 < writer.spent_usd <= 0.01 and "budget reached" in writer.problems


def test_every_tool_in_the_catalogs_has_a_saved_card() -> None:
    cards = load_cards()
    for suite in ("core", "hard"):
        assert all(card_key(tool_info(s)) in cards for s in build_catalog(1000, suite).tools)
