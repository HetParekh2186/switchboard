"""Keyword and embedding search. Both return one score per tool."""

from __future__ import annotations

from collections import Counter
from copy import copy
from typing import Any, Protocol

import numpy as np
import numpy.typing as npt

from switchboard.router.tools import words

Scores = npt.NDArray[Any]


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

        self._model = TextEmbedding(model)
        self._known: dict[str, Scores] = {}

    def embed(self, texts: list[str]) -> Scores:
        new = [t for t in dict.fromkeys(texts) if t not in self._known]
        # A batch is padded to its longest text, so a few texts of mixed length go one by one.
        size = 1 if len(new) < 64 else 64
        new.sort(key=len)
        for text, vector in zip(new, self._model.embed(new, batch_size=size), strict=True):
            self._known[text] = np.asarray(vector, dtype=np.float32)
        return np.stack([self._known[t] for t in texts]).astype(np.float32)

    def copy(self) -> FastEmbedder:
        """The same model with its own cache, which starts with everything known so far."""
        twin = copy(self)
        twin._known = dict(self._known)
        return twin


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
