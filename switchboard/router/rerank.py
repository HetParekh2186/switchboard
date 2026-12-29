"""Second look at the best candidates: a small model reads request and tool together.

Reading a pair is slow, so a second, quicker model says which pairs are worth it. It turns each
sentence into one vector and compares that with the vectors of the tools, made in advance.
"""

from __future__ import annotations

from collections.abc import Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Protocol

import numpy as np

from switchboard.router.search import WORKERS, Scores
from switchboard.router.tools import ToolInfo

MAX_LENGTH = 256


def tool_text(tool: ToolInfo) -> str:
    """What the reranker reads. Only published information, so new tools need no card."""
    params = ", ".join(tool.input_schema.get("properties", {}))
    return f"{tool.text} Parameters: {params or 'none'}."


class Reranker(Protocol):
    def prepare(self, tools: Sequence[ToolInfo]) -> None:
        """Do now what doesn't depend on a request."""
        ...

    def expect(self, sentences: Sequence[str]) -> None:
        """Start on these in the background: their closeness is about to be asked for."""
        ...

    def closeness(self, sentences: Sequence[str], tools: Sequence[ToolInfo]) -> Scores:
        """A quick guess: one row per sentence, one column per tool, higher is closer."""
        ...

    def scores(self, pairs: Sequence[tuple[str, ToolInfo]]) -> Scores:
        """How likely each request needs the tool next to it, from 0 to 1."""
        ...


class OnnxModel:
    """Reads texts one at a time, each on one thread, and several at once. In a batch, the
    rounding of a small model would make a text's result depend on the others."""

    def __init__(self, folder: Path, name: str, workers: ThreadPoolExecutor) -> None:
        import onnxruntime
        from tokenizers import Tokenizer

        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = 1
        self._session = onnxruntime.InferenceSession(
            str(folder / f"{name}.onnx"), options, providers=["CPUExecutionProvider"]
        )
        self._tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self._tokenizer.enable_truncation(MAX_LENGTH, strategy="longest_first")
        self._tokenizer.no_padding()
        self._workers = workers

    def __call__(self, texts: Sequence[tuple[str, ...]]) -> list[Scores]:
        return [f.result() for f in self.start(texts)]

    def start(self, texts: Sequence[tuple[str, ...]]) -> list[Future[Scores]]:
        """The longest first, so that no long text is still running when the others are done."""
        order = sorted(range(len(texts)), key=lambda i: -sum(map(len, texts[i])))
        running = {i: self._workers.submit(self._one, texts[i]) for i in order}
        return [running[i] for i in range(len(texts))]

    def _one(self, text: tuple[str, ...]) -> Scores:
        encoded = self._tokenizer.encode(text[0], text[1] if len(text) > 1 else None)
        inputs = {
            "input_ids": np.array([encoded.ids], dtype=np.int64),
            "attention_mask": np.array([encoded.attention_mask], dtype=np.int64),
            "token_type_ids": np.array([encoded.type_ids], dtype=np.int64),
        }
        result: Scores = np.asarray(self._session.run(None, inputs)[0])[0]
        return result


class OnnxReranker:
    """Runs the two trained models on the CPU, without PyTorch. See ``train.py``."""

    def __init__(self, folder: Path) -> None:
        workers = ThreadPoolExecutor(WORKERS)
        self._reader = OnnxModel(folder, "model", workers)
        self._selector = OnnxModel(folder, "selector", workers)
        self._tools: dict[str, Future[Scores]] = {}
        self._sentences: dict[str, Future[Scores]] = {}
        self._pairs: dict[tuple[str, ...], float] = {}

    @staticmethod
    def found_in(folder: Path) -> bool:
        return all((folder / f"{name}.onnx").exists() for name in ("model", "selector"))

    def prepare(self, tools: Sequence[ToolInfo]) -> None:
        self._vectors([tool_text(t) for t in tools], self._tools)

    def expect(self, sentences: Sequence[str]) -> None:
        self._start(sentences, self._sentences)

    def closeness(self, sentences: Sequence[str], tools: Sequence[ToolInfo]) -> Scores:
        columns = self._vectors([tool_text(t) for t in tools], self._tools)
        result: Scores = self._vectors(sentences, self._sentences) @ columns.T
        return result

    def scores(self, pairs: Sequence[tuple[str, ToolInfo]]) -> Scores:
        texts = [(request, tool_text(tool)) for request, tool in pairs]
        new = [t for t in dict.fromkeys(texts) if t not in self._pairs]
        for text, logit in zip(new, self._reader(new), strict=True):
            self._pairs[text] = float(1 / (1 + np.exp(-logit.item())))
        return np.array([self._pairs[t] for t in texts], dtype=np.float32)

    def forget(self) -> None:
        """Forget every request, but not the tools."""
        self._sentences.clear()
        self._pairs.clear()

    def _vectors(self, texts: Sequence[str], known: dict[str, Future[Scores]]) -> Scores:
        self._start(texts, known)
        return np.stack([known[t].result() for t in texts])

    def _start(self, texts: Sequence[str], known: dict[str, Future[Scores]]) -> None:
        new = [t for t in dict.fromkeys(texts) if t not in known]
        known.update(zip(new, self._selector.start([(t,) for t in new]), strict=True))
