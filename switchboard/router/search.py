"""Keyword and embedding search. Both return one score per tool."""

from __future__ import annotations

import os
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from copy import copy
from typing import Any, Protocol

import numpy as np
import numpy.typing as npt

from switchboard.router.tools import words

Scores = npt.NDArray[Any]

WORKERS = min(16, os.cpu_count() or 1)
"""How many texts a small model reads at once, each on one thread. Splitting one short text
between threads takes two to three times as long."""


class BM25:
    def __init__(self, documents: list[str], k1: float = 1.2, b: float = 0.75) -> None:
        counts = [Counter(words(d)) for d in documents]
        self._index = {w: i for i, w in enumerate(sorted({w for c in counts for w in c}))}
        tf = np.zeros((len(self._index), len(documents)), dtype=np.float32)
        for column, count in enumerate(counts):
            for word, n in count.items():
                tf[self._index[word], column] = n
        length = tf.sum(axis=0)
        having = (tf > 0).sum(axis=1)
        idf = np.log(1 + (len(documents) - having + 0.5) / (having + 0.5))
        norm = k1 * (1 - b + b * length / max(float(length.mean()), 1.0))
        self._weights: Scores = (idf[:, None] * tf * (k1 + 1) / (tf + norm)).astype(np.float32)

    def scores(self, query: str) -> Scores:
        rows = [self._index[w] for w in set(words(query)) if w in self._index]
        total: Scores = self._weights[rows].sum(axis=0)
        return total


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> Scores:
        """One unit-length row per text."""
        ...


class FastEmbedder:
    """A small ONNX model that runs on the CPU. Texts never leave the machine."""

    def __init__(self, model: str = "BAAI/bge-small-en-v1.5") -> None:
        from fastembed import TextEmbedding

        self._model = TextEmbedding(model, threads=1)
        self._workers = ThreadPoolExecutor(WORKERS)
        self._known: dict[str, Scores] = {}
        self._kept: dict[str, Scores] = {}

    def embed(self, texts: list[str]) -> Scores:
        new = [t for t in dict.fromkeys(texts) if t not in self._known]
        new.sort(key=len, reverse=True)  # so that no long text starts last
        for text, vector in zip(new, self._workers.map(self._one, new), strict=True):
            self._known[text] = vector
        return np.stack([self._known[t] for t in texts]).astype(np.float32)

    def _one(self, text: str) -> Scores:
        return np.asarray(next(iter(self._model.embed([text]))), dtype=np.float32)

    def copy(self) -> FastEmbedder:
        """The same model with its own cache, which starts with everything known so far."""
        twin = copy(self)
        twin._kept, twin._known = dict(self._known), dict(self._known)
        return twin

    def forget(self) -> None:
        """Forget every text since this copy was made."""
        self._known = dict(self._kept)


class Dense:
    def __init__(self, documents: list[str], embedder: Embedder) -> None:
        self._embedder = embedder
        self._matrix = embedder.embed(documents)

    def scores(self, queries: list[str]) -> Scores:
        """One row per query, one column per document."""
        result: Scores = self._embedder.embed(queries) @ self._matrix.T
        return result


def reciprocal_ranks(scores: Scores, counted: Scores, constant: int = 4) -> Scores:
    """1 for the best score, falling towards 0. Only ``counted`` items take up a rank, and
    equal scores share one, so the order of the catalog never decides anything."""
    ahead = np.searchsorted(np.sort(-scores[counted]), -scores, side="left")
    result: Scores = (constant / (constant + ahead)).astype(np.float32)
    return result
