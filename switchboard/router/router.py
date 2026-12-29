"""Ranks tools for the next step of a task."""

from __future__ import annotations

import itertools
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np

from switchboard.router.cards import ToolCard, card_key
from switchboard.router.cousage import CoUsageGraph
from switchboard.router.families import families
from switchboard.router.lookups import follow_ups, lookups
from switchboard.router.rerank import Reranker
from switchboard.router.search import BM25, Dense, Embedder, Scores, reciprocal_ranks
from switchboard.router.tools import ToolInfo, words


@dataclass(frozen=True)
class Step:
    """A call the agent has already made."""

    tool: str
    result: str
    ok: bool = True


@dataclass(frozen=True)
class RouterConfig:
    """Every stage can be switched off to measure what it adds. The weights were chosen on
    ToolStorm's dev templates."""

    search: bool = True
    """Search each part of the request, by meaning and keyword, on the servers it names. If
    off, rank by similarity to the whole request and use no other stage."""
    families: bool = True
    """Show the plainest version of each tool before any other version, and none at all of a
    tool that is already shown because the run has used it."""
    results: bool = True
    """Also search for the instructions found in recent results."""
    lookups: float = 0.8
    """Score of a lookup, as a share of the score of the tool that needs it."""
    read_first: float = 0.35
    """Bonus for read-only tools on the first step."""
    unused_server: float = 0.15
    """Bonus for servers that the request names and the run hasn't used yet."""
    follow_up: float = 0.3
    """Bonus for tools that read one of the things the last call has just listed."""
    graph: float = 0.3
    card_requests: float = 1.0
    """Weight of similarity to a card's example requests, next to the tool's own text. Only
    matters if the router is given cards, which hasn't helped yet (docs/roadmap.md)."""
    card_words: bool = False
    """Add the cards' example requests to keyword search."""
    rerank: float = 0.5
    """Weight of the reranker's score, if there is a reranker."""
    rerank_top: int = 20
    """How many of the best new tools the reranker may move up."""
    rerank_likely: int = 3
    """How many of them it reads next to each sentence: those its quick look finds closest."""
    rerank_similar: int = 2
    """How many it reads besides those: the best of the rest by meaning and keyword."""
    rerank_pairs: int = 20
    """With more pairs than this, it reads only one tool per sentence besides the likely ones.
    Long requests decide how long the slowest steps take."""
    long_sentence: int = 20
    """It reads sentences with more words than this in pieces, since they ask for several
    things at once."""
    rerank_spread: float = 2.0
    """Lower means that the best tool of every sentence comes before the second best of any."""
    sticky: int = 6
    """Keep this many of the tools used last."""


EMBEDDING_ONLY = RouterConfig(search=False)

_SENTENCE = re.compile(r"(?<=[.;:!?])\s+|\n+")
_CLAUSE = re.compile(r",\s+|\s+(?:and|then)\s+")


_QUOTE = re.compile(r'"[^"\n]*"')


def _split(pattern: re.Pattern[str], text: str) -> list[str]:
    """Never inside quotes: the colon of an issue called "Outage: api" ends no sentence."""
    quotes = [q.span() for q in _QUOTE.finditer(text)]
    found, start = [], 0
    for cut in pattern.finditer(text):
        if not any(opened < cut.start() and cut.end() < closed for opened, closed in quotes):
            found.append(text[start : cut.start()])
            start = cut.end()
    return [*found, text[start:]]


def parts(text: str) -> list[str]:
    """Its sentences and their clauses. Very short clauses say too little."""
    whole = [s for s in _split(_SENTENCE, text) if s.strip()]
    clauses = [c for s in whole for c in _split(_CLAUSE, s)]
    found = [*(whole or [text]), *(c for c in clauses if len(c.split()) >= 3)]
    return list(dict.fromkeys(p.strip() for p in found))


def sentences(text: str, long: int, min_words: int = 3) -> list[str]:
    """Its sentences, those with more than ``long`` words in pieces."""
    found = []
    for sentence in _split(_SENTENCE, text):
        found += _pieces(sentence) if len(sentence.split()) > long else [sentence]
    return [s.strip() for s in found if len(s.split()) >= min_words]


def _pieces(sentence: str, min_words: int = 8) -> list[str]:
    """Its clauses, short ones joined with what follows."""
    found = [""]
    for clause in _split(_CLAUSE, sentence):
        if len(found[-1].split()) >= min_words:
            found.append("")
        found[-1] += f", {clause}" if found[-1] else clause
    return found


def instructions(result: str, min_words: int = 8) -> list[str]:
    """Prose inside a tool result, such as a handbook page or the body of an email."""

    def texts(value: Any) -> list[str]:
        if isinstance(value, str):
            return [value] if len(value.split()) >= min_words else []
        inner = value.values() if isinstance(value, dict) else value
        return [t for v in inner for t in texts(v)] if isinstance(value, dict | list) else []

    try:
        return texts(json.loads(result))
    except ValueError:
        return texts(result)


def _confidence(similarity: Scores) -> float:
    """0 for a part that matches nothing well ("as a number"), 1 for a clear one."""
    return float(np.clip((similarity.max() - 0.5) / 0.25, 0, 1))


def _agreement(meaning: Scores, keyword: Scores) -> Scores:
    """Highest for tools that are near the top both by meaning and by keyword."""
    every = np.ones(len(meaning), dtype=bool)
    result: Scores = reciprocal_ranks(meaning, every) + reciprocal_ranks(keyword, every)
    return result


class Router:
    def __init__(
        self,
        tools: list[ToolInfo],
        embedder: Embedder,
        config: RouterConfig | None = None,
        graph: CoUsageGraph | None = None,
        cards: dict[str, ToolCard] | None = None,
        reranker: Reranker | None = None,
    ) -> None:
        self.reranker = reranker
        if reranker is not None:
            reranker.prepare(tools)
        self.tools, self.config = tools, config or RouterConfig()
        self.graph = graph or CoUsageGraph()
        self._index = {t.name: i for i, t in enumerate(tools)}
        self._dense = Dense([t.text for t in tools], embedder)
        found = [(cards or {}).get(card_key(t)) for t in tools]
        requests = [c.requests if c else () for c in found]
        self._examples = Dense([r for rs in requests for r in rs], embedder) if cards else None
        self._example_of = np.array([i for i, rs in enumerate(requests) for _ in rs], dtype=int)
        extra = requests if self.config.card_words else [()] * len(tools)
        self._bm25 = BM25([" ".join([t.full_text, *e]) for t, e in zip(tools, extra, strict=True)])
        self._lookups = lookups(tools)
        self._follow_ups = follow_ups(tools, self._lookups)
        place, plainest = [0] * len(tools), list(range(len(tools)))
        if self.config.families:
            place, plainest = families(tools, embedder)
        self._place, self._plainest = np.array(place), np.array(plainest)
        self._read_only = np.array([t.read_only for t in tools])
        server_of = np.array([t.server for t in tools])
        self._tools_on = {str(s): server_of == s for s in dict.fromkeys(server_of)}
        self._server_words = {s: " ".join(words(s.replace("_", " "))) for s in self._tools_on}

    def rank(self, task: str, history: list[Step] | None = None, k: int = 10) -> list[ToolInfo]:
        """The ``k`` tools to show for the next step, best first."""
        history = history or []
        if self.config.search and self.reranker is not None:
            self.reranker.expect(list(self._sentences(task, history)))
        if not self.config.search:
            score, kept = self._dense.scores([task])[0], []
        else:
            recent = dict.fromkeys(s.tool for s in reversed(history) if s.ok)
            known = [self._index[t] for t in recent if t in self._index]
            kept = known[: self.config.sticky]
            score = self._score(task, history)
            score = score - 10.0 * np.isin(self._plainest, self._plainest[kept])
        order = self._order(score, task, history, kept)
        return [self.tools[i] for i in (kept + order)[:k]]

    def find(self, query: str, task: str = "") -> list[ToolInfo]:
        """All tools that fit a search in the agent's own words, best first. If the query
        names no server, only those that the task names are searched."""
        if not self.config.search:
            score = match = self._dense.scores([query])[0]
        else:
            named = self._named_servers(query) or self._named_servers(task)
            match = self._search(query, named)
            score = match - 10.0 * (self._place > 0)
        return [self.tools[i] for i in self._order(score, query, [], []) if match[i] > 0]

    def _order(self, score: Scores, task: str, history: list[Step], kept: list[int]) -> list[int]:
        """Every tool but the kept ones by score, after the reranker's look at the best."""
        order = [int(i) for i in np.argsort(-score, kind="stable") if int(i) not in kept]
        if self.config.search and self.reranker is not None:
            top = order[: self.config.rerank_top]
            sure = self._rerank(task, history, top)
            best = np.argsort(-(score[top] + self.config.rerank * sure), kind="stable")
            order[: len(top)] = [top[int(i)] for i in best]
        return order

    def _rerank(self, task: str, history: list[Step], top: list[int]) -> Scores:
        """Highest score of each tool over the sentences of the request and of the
        instructions found so far, lowered by its place among the tools for that sentence. If
        a sentence or its line names servers, it is read only with their tools."""
        assert self.reranker is not None
        servers = self._sentences(task, history)
        found = list(servers)
        best = np.zeros(len(top), dtype=np.float32)
        if not found:
            return best
        likely = self.reranker.closeness(found, [self.tools[i] for i in top])
        similar = self._similarity(found)[:, top]
        config, similar_ones = self.config, self.config.rerank_similar
        if len(found) * (config.rerank_likely + similar_ones) > config.rerank_pairs:
            similar_ones = min(similar_ones, 1)
        pairs, columns, ends = [], [], [0]
        for sentence, close, meaning in zip(found, likely, similar, strict=True):
            fits = np.flatnonzero(self._on(servers[sentence])[top])
            keyword = self._bm25.scores(sentence)[top]
            likely_ones = np.argsort(-close[fits], kind="stable")[: config.rerank_likely]
            both = _agreement(meaning[fits], keyword[fits])
            rest = [i for i in np.argsort(-both, kind="stable") if i not in likely_ones]
            for i in fits[np.array([*likely_ones, *rest[:similar_ones]], dtype=int)]:
                pairs.append((sentence, self.tools[top[i]]))
                columns.append(i)
            ends.append(len(pairs))
        if pairs:
            scores = np.array(self.reranker.scores(pairs))
            for start, end in itertools.pairwise(ends):
                ahead = np.argsort(np.argsort(-scores[start:end], kind="stable"), kind="stable")
                spread = self.config.rerank_spread
                scores[start:end] *= spread / (spread + ahead)
            np.maximum.at(best, columns, scores)
        return best

    def _sentences(self, task: str, history: list[Step]) -> dict[str, list[str]]:
        """Those of the request and of the instructions in recent results, with their
        servers."""
        texts = [task]
        for step in history[-6:] if self.config.results else []:
            texts += instructions(step.result) if step.ok else []
        found: dict[str, list[str]] = {}
        for text in texts:
            for sentence, servers in self._with_servers(
                text, lambda line: sentences(line, self.config.long_sentence)
            ):
                found.setdefault(sentence, servers)
        return found

    def _with_servers(
        self, text: str, split: Callable[[str], list[str]]
    ) -> list[tuple[str, list[str]]]:
        """Each piece of the text with the servers it names, or else those its line names. In
        a list of steps, "Keep it open" is about the server of that step."""
        found = []
        for line in text.split("\n"):
            around = self._named_servers(line)
            pieces = split(line) if line.strip() else []
            found += [(piece, self._named_servers(piece) or around) for piece in pieces]
        return found

    def _score(self, task: str, history: list[Step]) -> Scores:
        config = self.config
        named = self._named_servers(task)
        match, servers = self._search(task, named), list(named)
        for step in history[-6:] if config.results else []:
            for text in instructions(step.result) if step.ok else []:
                mentioned = self._named_servers(text)
                match = np.maximum(match, self._search(text, mentioned or named))
                servers += mentioned

        score = np.maximum(match, config.lookups * self._lookup_scores(match))
        if not history:
            score = score + config.read_first * self._read_only
        used = {self.tools[self._index[s.tool]].server for s in history if s.tool in self._index}
        if unused := [s for s in named if s not in used]:
            score = score + config.unused_server * self._on(unused)
        if history:
            if history[-1].ok and history[-1].tool in self._index:
                score[self._follow_ups[self._index[history[-1].tool]]] += config.follow_up
            for name, probability in self.graph.after(history[-1].tool).items():
                if name in self._index:
                    score[self._index[name]] += config.graph * probability
        # Other versions come after every plainest one, tools on other servers come last.
        result: Scores = score - 10.0 * (self._place > 0) - 100.0 * ~self._on(servers)
        return result

    def _named_servers(self, text: str) -> list[str]:
        """Servers whose full name appears in the text."""
        padded = f" {' '.join(words(text))} "
        return [s for s, name in self._server_words.items() if f" {name} " in padded]

    def _on(self, servers: list[str]) -> Scores:
        """Tools on these servers, or every tool if there are none."""
        if not servers:
            return np.ones(len(self.tools), dtype=bool)
        found: Scores = np.logical_or.reduce([self._tools_on[s] for s in servers])
        return found

    def _search(self, text: str, fallback: list[str]) -> Scores:
        """How well each tool fits the part of the text it fits best: 1 if it is first for
        a clear part, both by meaning and by keyword, falling towards 0. Parts with no server
        in their line are searched on the ``fallback`` ones."""
        pieces = self._with_servers(text, parts)
        meaning = np.zeros(len(self.tools), dtype=np.float32)
        keyword = np.zeros(len(self.tools), dtype=np.float32)
        if not pieces:
            return meaning
        similar = self._similarity([query for query, _ in pieces])
        for (query, servers), similarity in zip(pieces, similar, strict=True):
            allowed = self._on(servers or fallback)
            similarity = np.where(allowed, similarity, 0)
            sure = _confidence(similarity)
            found = np.where(allowed, self._bm25.scores(query), 0)
            meaning = np.maximum(meaning, sure * self._ranks(similarity))
            keyword = np.maximum(keyword, sure * self._ranks(found))
        result: Scores = (meaning + keyword) / 2
        return result

    def _similarity(self, queries: list[str]) -> Scores:
        """One row per query: similarity to each tool's text or its closest example request."""
        own = self._dense.scores(queries)
        if self._examples is None or not self.config.card_requests:
            return own
        closest = np.zeros_like(own)
        by_example = self._examples.scores(queries)
        np.maximum.at(closest.T, self._example_of, by_example.T)
        weight = self.config.card_requests
        result: Scores = (own + weight * closest) / (1 + weight)
        return result

    def _ranks(self, score: Scores) -> Scores:
        ranks = reciprocal_ranks(score, self._place == 0)
        result: Scores = np.where(score > 0, ranks, 0)
        return result

    def _lookup_scores(self, likely: Scores) -> Scores:
        """Pass the score of likely tools on to what they need, two lookups deep."""
        found = np.zeros_like(likely)
        for _ in range(2):
            score = np.where(self._place == 0, np.maximum(likely, found), 0)
            for index in np.argsort(-score)[:12]:
                for reader in self._lookups[index]:
                    found[reader] = max(found[reader], 0.9 * score[index])
        return found
