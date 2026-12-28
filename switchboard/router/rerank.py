"""Second look at the best candidates: a small model reads request and tool together."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

import numpy as np

from switchboard.router.search import Scores
from switchboard.router.tools import ToolInfo

MAX_LENGTH = 256
BATCH = 16


def tool_text(tool: ToolInfo) -> str:
    """What the reranker reads. Only published information, so new tools need no card."""
    params = ", ".join(tool.input_schema.get("properties", {}))
    return f"{tool.text} Parameters: {params or 'none'}."


class Reranker(Protocol):
    def scores(self, pairs: Sequence[tuple[str, ToolInfo]]) -> Scores:
        """How likely each request needs the tool next to it, from 0 to 1."""
        ...


class OnnxReranker:
    """Runs a trained model on the CPU, without PyTorch. See ``train.py``."""

    def __init__(self, folder: Path, threads: int = 8) -> None:
        import onnxruntime
        from tokenizers import Tokenizer

        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = threads
        self._session = onnxruntime.InferenceSession(
            str(folder / "model.onnx"), options, providers=["CPUExecutionProvider"]
        )
        self._tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self._tokenizer.enable_truncation(MAX_LENGTH, strategy="longest_first")
        self._tokenizer.enable_padding()
        self._known: dict[tuple[str, str], float] = {}

    def scores(self, pairs: Sequence[tuple[str, ToolInfo]]) -> Scores:
        texts = [(request, tool_text(tool)) for request, tool in pairs]
        new = [t for t in dict.fromkeys(texts) if t not in self._known]
        # Similar lengths together, so little time goes into padding.
        new.sort(key=lambda t: len(t[0]) + len(t[1]))
        for start in range(0, len(new), BATCH):
            chunk = new[start : start + BATCH]
            encoded = self._tokenizer.encode_batch(chunk)
            inputs = {
                "input_ids": np.array([e.ids for e in encoded], dtype=np.int64),
                "attention_mask": np.array([e.attention_mask for e in encoded], dtype=np.int64),
                "token_type_ids": np.array([e.type_ids for e in encoded], dtype=np.int64),
            }
            logits = np.asarray(self._session.run(None, inputs)[0]).reshape(-1)
            for text, p in zip(chunk, 1 / (1 + np.exp(-logits)), strict=True):
                self._known[text] = float(p)
        return np.array([self._known[t] for t in texts], dtype=np.float32)
