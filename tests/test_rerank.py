import random
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest
from test_router import TOOLS, WordEmbedder, names

from switchboard.router import Router, RouterConfig, Step, ToolInfo
from switchboard.router.cards import ToolCard, card_key
from switchboard.router.rerank import OnnxModel, OnnxReranker, tool_text
from switchboard.router.router import sentences
from switchboard.router.search import Scores
from switchboard.router.tools import words
from switchboard.router.train import ExampleMaker


class Quick:
    """Finds the tools closest whose names share the most words with the sentence."""

    def prepare(self, tools: Sequence[ToolInfo]) -> None:
        self.prepared = len(tools)

    def expect(self, found: Sequence[str]) -> None:
        self.expected = list(found)

    def closeness(self, found: Sequence[str], tools: Sequence[ToolInfo]) -> Scores:
        shared = [[len(set(words(s)) & set(words(t.name))) for t in tools] for s in found]
        return np.array(shared, dtype=np.float32)


class Likes(Quick):
    """Scores one tool 1 and all others 0, and remembers what it was asked."""

    def __init__(self, tool: str) -> None:
        self.tool = tool
        self.asked: list[tuple[str, str]] = []

    def scores(self, pairs: Sequence[tuple[str, ToolInfo]]) -> Scores:
        self.asked += [(s, t.name) for s, t in pairs]
        return np.array([float(t.name == self.tool) for _, t in pairs], dtype=np.float32)


TASK = "Refund the payment. Post a message in the channel."


def test_reranker_moves_its_choice_up() -> None:
    config = RouterConfig(rerank=5, rerank_similar=len(TOOLS), rerank_pairs=99)
    router = Router(TOOLS, WordEmbedder(), config, reranker=Likes("files_read_file"))
    assert names(router, TASK)[0] == "files_read_file"
    assert len(names(router, TASK)) == len(TOOLS)


def test_reranker_reads_single_sentences_with_their_closest_tools() -> None:
    judge = Likes("none")
    config = RouterConfig(rerank_likely=1, rerank_similar=1)
    names(Router(TOOLS, WordEmbedder(), config, reranker=judge), TASK)
    assert len(judge.asked) == 4
    assert {s for s, _ in judge.asked} == set(sentences(TASK))
    assert ("Refund the payment.", "pay_refund_payment") in judge.asked


def test_a_tool_missed_by_the_quick_look_is_still_read_if_the_words_fit() -> None:
    class Wrong(Likes):
        def closeness(self, found: Sequence[str], tools: Sequence[ToolInfo]) -> Scores:
            return -super().closeness(found, tools)

    judge = Wrong("none")
    config = RouterConfig(rerank_likely=1, rerank_similar=1)
    names(Router(TOOLS, WordEmbedder(), config, reranker=judge), TASK)
    assert ("Refund the payment.", "pay_refund_payment") in judge.asked
    assert len(set(judge.asked)) == len(judge.asked) == 4


def test_long_requests_get_fewer_pairs_per_sentence() -> None:
    for limit, pairs in ((8, 8), (7, 6)):
        judge = Likes("none")
        config = RouterConfig(rerank_likely=2, rerank_similar=2, rerank_pairs=limit)
        names(Router(TOOLS, WordEmbedder(), config, reranker=judge), TASK)
        assert len(judge.asked) == pairs


def test_tools_are_prepared_before_the_first_request() -> None:
    judge = Likes("none")
    Router(TOOLS, WordEmbedder(), reranker=judge)
    assert judge.prepared == len(TOOLS)


def test_sentences_are_announced_before_the_search() -> None:
    judge = Likes("none")
    names(Router(TOOLS, WordEmbedder(), reranker=judge), TASK)
    assert judge.expected == sentences(TASK)


def test_reranker_only_sees_the_top_and_keeps_the_rest_in_order() -> None:
    config = RouterConfig(rerank_top=3)
    judge = Likes("none")
    plain = names(Router(TOOLS, WordEmbedder(), config), TASK)
    assert names(Router(TOOLS, WordEmbedder(), config, reranker=judge), TASK) == plain
    assert {n for _, n in judge.asked} == set(plain[:3])


class Fixed(Quick):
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


def test_every_text_is_read_once_until_forgotten() -> None:
    asked: list[tuple[str, ...]] = []

    class Model(OnnxModel):
        def __init__(self) -> None:
            self._workers = ThreadPoolExecutor(2)

        def _one(self, text: tuple[str, ...]) -> Scores:
            asked.append(text)
            return np.array([len(text[0]), 1], dtype=np.float32)[: 3 - len(text)]

    reranker = OnnxReranker.__new__(OnnxReranker)
    reranker._reader = reranker._selector = Model()
    reranker._tools, reranker._sentences, reranker._pairs = {}, {}, {}
    reranker.prepare(TOOLS)
    assert len(asked) == len({tool_text(t) for t in TOOLS})
    for new in (3, 0):  # two sentences and one pair, then nothing
        asked.clear()
        assert reranker.closeness(["abc", "de"], TOOLS).shape == (2, len(TOOLS))
        assert (
            reranker.scores([("abc", TOOLS[0])] * 2).tolist()
            == [pytest.approx(0.9526, abs=1e-4)] * 2
        )
        assert len(asked) == new
    reranker.forget()
    reranker.expect(["abc"])
    reranker.closeness(["abc"], TOOLS)
    assert asked == [("abc",)]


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
