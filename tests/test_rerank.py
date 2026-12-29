import random
from collections.abc import Sequence

import numpy as np
from test_router import TOOLS, WordEmbedder, names

from switchboard.router import Router, RouterConfig, Step, ToolInfo
from switchboard.router.cards import ToolCard, card_key
from switchboard.router.rerank import tool_text
from switchboard.router.router import sentences
from switchboard.router.search import Scores
from switchboard.router.train import ExampleMaker


class Likes:
    """Scores one tool 1 and all others 0, and remembers what it was asked."""

    def __init__(self, tool: str) -> None:
        self.tool = tool
        self.asked: list[tuple[str, str]] = []

    def scores(self, pairs: Sequence[tuple[str, ToolInfo]]) -> Scores:
        self.asked += [(s, t.name) for s, t in pairs]
        return np.array([float(t.name == self.tool) for _, t in pairs], dtype=np.float32)


TASK = "Refund the payment. Post a message in the channel."


def test_reranker_moves_its_choice_up() -> None:
    config = RouterConfig(rerank=5)
    router = Router(TOOLS, WordEmbedder(), config, reranker=Likes("files_read_file"))
    assert names(router, TASK)[0] == "files_read_file"
    assert len(names(router, TASK)) == len(TOOLS)


def test_reranker_reads_single_sentences_with_their_closest_tools() -> None:
    judge = Likes("none")
    config = RouterConfig(rerank_per_sentence=2)
    names(Router(TOOLS, WordEmbedder(), config, reranker=judge), TASK)
    assert len(judge.asked) == 4
    assert {s for s, _ in judge.asked} == set(sentences(TASK))
    assert ("Refund the payment.", "pay_refund_payment") in judge.asked


def test_reranker_only_sees_the_top_and_keeps_the_rest_in_order() -> None:
    config = RouterConfig(rerank_top=3)
    judge = Likes("none")
    plain = names(Router(TOOLS, WordEmbedder(), config), TASK)
    assert names(Router(TOOLS, WordEmbedder(), config, reranker=judge), TASK) == plain
    assert {n for _, n in judge.asked} == set(plain[:3])


class Fixed:
    """Gives every pair the score written down for it."""

    def __init__(self, table: dict[tuple[str, str], float]) -> None:
        self.table = table

    def scores(self, pairs: Sequence[tuple[str, ToolInfo]]) -> Scores:
        return np.array([self.table.get((s, t.name), 0) for s, t in pairs], dtype=np.float32)


def test_best_tool_of_each_sentence_comes_before_the_second_best_of_any() -> None:
    first, second = sentences(TASK)
    judge = Fixed(
        {
            (first, "pay_refund_payment"): 0.99,
            (first, "pay_list_payments"): 0.98,
            (second, "chat_post_message"): 0.7,
        }
    )
    router = Router(TOOLS, WordEmbedder(), RouterConfig(rerank_spread=2), reranker=judge)
    top = [TOOLS.index(t) for t in TOOLS]
    best = dict(zip((t.name for t in TOOLS), router._rerank(TASK, [], top), strict=True))
    assert best["pay_refund_payment"] > best["chat_post_message"] > best["pay_list_payments"]


def test_reranker_reads_instructions_from_results() -> None:
    page = "If the balance is too high then refund the payment right away."
    judge = Likes("none")
    router = Router(TOOLS, WordEmbedder(), reranker=judge)
    names(router, "Follow the steps in the file", [Step("files_read_file", page)])
    assert page in {s for s, _ in judge.asked}


def test_tool_text_is_made_of_published_facts() -> None:
    assert tool_text(TOOLS[0]) == "pay refund payment. Refund a payment. Parameters: payment_id."


def test_training_examples_are_labelled_correctly() -> None:
    cards = {
        card_key(t): ToolCard(t.description, "", "", (f"request for {t.name}",)) for t in TOOLS
    }
    maker = ExampleMaker(TOOLS, cards, WordEmbedder())
    rng = random.Random(0)
    for _ in range(100):
        ex = maker.example(rng, ["pay", "chat"])
        assert not set(ex.right) & set(ex.wrong)
        assert all(f"request for {TOOLS[i].name}" in ex.request for i in ex.right)
        assert not any(f"request for {TOOLS[i].name}" in ex.request for i in ex.wrong)
        assert 1 not in ex.right + ex.wrong  # another version of a tool
        assert all(TOOLS[i].server in ("pay", "chat") for i in ex.right + ex.wrong)
