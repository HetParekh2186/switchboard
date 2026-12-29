"""Trains the reranker's two models on the example requests of tool cards.

Real requests ask for several things at once, so examples are joined into longer ones. Each
such request has several right tools. The wrong ones come from the same servers, mostly those
that look most like a right one. Needs the ``train`` extra.
"""

from __future__ import annotations

import random
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from switchboard.router.cards import ToolCard, card_key
from switchboard.router.families import families
from switchboard.router.rerank import MAX_LENGTH, tool_text
from switchboard.router.search import Embedder
from switchboard.router.tools import ToolInfo

BASE = "cross-encoder/ms-marco-MiniLM-L6-v2"
BASE_REVISION = "233902d25c440f23af6f7d6e94d2946bac0bee0a"
SELECTOR_BASE = "sentence-transformers/all-MiniLM-L6-v2"
SELECTOR_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"


@dataclass(frozen=True)
class Example:
    request: str
    right: tuple[int, ...]
    """Indices of the tools it needs."""
    wrong: tuple[int, ...]


class ExampleMaker:
    """Only the plainest version of each tool takes part: the router puts the others last by
    itself, and a request rarely says which version it wants."""

    def __init__(
        self, tools: list[ToolInfo], cards: dict[str, ToolCard], embedder: Embedder
    ) -> None:
        self.tools = tools
        self._requests: dict[int, tuple[str, ...]] = {}
        self.by_server: dict[str, list[int]] = defaultdict(list)
        for index, place in enumerate(families(tools, embedder)[0]):
            card = cards.get(card_key(tools[index]))
            if place == 0 and card:
                self._requests[index] = card.requests
                self.by_server[tools[index].server].append(index)
        vectors = embedder.embed([t.description.split("] ", 1)[-1] for t in tools])
        self._alike = vectors @ vectors.T

    def example(self, rng: random.Random, servers: list[str], shown: int = 12) -> Example:
        chosen = rng.sample(servers, min(rng.choice((1, 1, 2, 3)), len(servers)))
        pool = [i for s in chosen for i in self.by_server[s]]
        right = rng.sample(pool, min(rng.choice((1, 1, 2, 3, 4, 5)), len(pool)))
        texts = [rng.choice(self._requests[i]).rstrip(".") for i in right]
        request = texts[0]
        for text in texts[1:]:
            joint = rng.choice((". ", ". ", ", and ", ", then ", ". Then "))
            request += joint + (text if joint == ". " else text[0].lower() + text[1:])
        # Near-copies of a right tool are left out: they would be right as well.
        near = self._alike[right].max(axis=0)
        others = [i for i in pool if i not in right and near[i] < 0.93]
        others.sort(key=lambda i: -near[i])
        wanted = max(shown - len(right), 1)
        hard = others[: wanted // 2]
        rest = others[wanted // 2 :]
        easy = rng.sample(rest, min(wanted - len(hard), len(rest)))
        return Example(request + ".", tuple(right), (*hard, *easy))


def _servers(maker: ExampleMaker, held_out: set[str], held: bool) -> list[str]:
    return [s for s in maker.by_server if (s in held_out) == held]


def _average_precision(right_in_order: Any) -> float:
    hits = np.cumsum(right_in_order) / np.arange(1, len(right_in_order) + 1)
    return float((hits * right_in_order).sum() / right_in_order.sum())


def train(
    makers: list[ExampleMaker],
    folder: Path,
    held_out: set[str],
    examples: int = 30_000,
    batch: int = 24,
    rate: float = 3e-5,
    seed: int = 0,
) -> dict[str, float]:
    """Train on every server but the held-out ones, save an ONNX model to ``folder``, and
    return the average precision before and after, on seen and held-out servers."""
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    torch.manual_seed(seed)
    rng = random.Random(seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    tokenizer = AutoTokenizer.from_pretrained(BASE, revision=BASE_REVISION)
    model: Any = AutoModelForSequenceClassification.from_pretrained(BASE, revision=BASE_REVISION)
    model.to(device)

    def logits(found: list[tuple[ExampleMaker, Example]]) -> tuple[Any, Any]:
        pairs, labels = [], []
        for maker, ex in found:
            for index in (*ex.right, *ex.wrong):
                pairs.append((ex.request, tool_text(maker.tools[index])))
                labels.append(float(index in ex.right))
        encoded = tokenizer(
            [a for a, _ in pairs],
            [b for _, b in pairs],
            padding=True,
            truncation=True,
            max_length=MAX_LENGTH,
            return_tensors="pt",
        ).to(device)
        with torch.autocast(device, dtype=torch.float16, enabled=device == "cuda"):
            out = model(**encoded).logits.squeeze(-1)
        return out.float(), torch.tensor(labels, device=device)

    def precision(held: bool) -> float:
        test_rng, scores = random.Random(seed + 1), []
        model.eval()
        with torch.no_grad():
            for i in range(300):
                maker = makers[i % len(makers)]
                ex = maker.example(test_rng, _servers(maker, held_out, held), shown=20)
                out, labels = logits([(maker, ex)])
                ranked = labels[out.argsort(descending=True)].cpu().numpy()
                scores.append(_average_precision(ranked))
        model.train()
        return float(np.mean(scores))

    report = {"seen, before": precision(False), "held out, before": precision(True)}
    steps = examples // batch
    optimizer = torch.optim.AdamW(model.parameters(), lr=rate, weight_decay=0.01)
    schedule = torch.optim.lr_scheduler.OneCycleLR(
        optimizer, max_lr=rate, total_steps=steps, pct_start=0.1
    )
    scaler = torch.amp.GradScaler(device, enabled=device == "cuda")
    loss_of = torch.nn.BCEWithLogitsLoss()
    for step in range(steps):
        maker = makers[step % len(makers)]
        known = _servers(maker, held_out, False)
        out, labels = logits([(maker, maker.example(rng, known)) for _ in range(batch)])
        loss = loss_of(out, labels)
        optimizer.zero_grad()
        scaler.scale(loss).backward()
        scaler.unscale_(optimizer)
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        scaler.step(optimizer)
        scaler.update()
        schedule.step()
        if step % 100 == 0:
            print(f"step {step}/{steps}  loss {loss.item():.3f}", flush=True)
    report |= {"seen, after": precision(False), "held out, after": precision(True)}
    model.config.return_dict = False
    _export(model.to("cpu").eval(), tokenizer, folder, "model", ["a tool", "b"])
    return report


def train_selector(
    makers: list[ExampleMaker],
    folder: Path,
    held_out: set[str],
    examples: int = 24_000,
    batch: int = 20,
    rate: float = 5e-5,
    seed: int = 0,
) -> dict[str, float]:
    """Train the quick model that picks what the reranker reads. A request's vector should be
    closer to those of the tools it needs than to those of the others."""
    import torch
    from torch.nn import functional
    from transformers import AutoModel, AutoTokenizer

    torch.manual_seed(seed)
    rng = random.Random(seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    tokenizer = AutoTokenizer.from_pretrained(SELECTOR_BASE, revision=SELECTOR_REVISION)

    class Encoder(torch.nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.inner = AutoModel.from_pretrained(SELECTOR_BASE, revision=SELECTOR_REVISION)

        def forward(self, input_ids: Any, attention_mask: Any, token_type_ids: Any) -> Any:
            hidden = self.inner(input_ids, attention_mask, token_type_ids)[0].float()
            mask = attention_mask[..., None].float()
            return functional.normalize((hidden * mask).sum(1) / mask.sum(1), dim=-1)

    model = Encoder().to(device)

    def encode(texts: list[str]) -> Any:
        encoded = tokenizer(
            texts, padding=True, truncation=True, max_length=MAX_LENGTH, return_tensors="pt"
        ).to(device)
        with torch.autocast(device, dtype=torch.float16, enabled=device == "cuda"):
            return model(**encoded)

    def closeness(found: list[tuple[ExampleMaker, Example]]) -> list[tuple[Any, Any]]:
        requests = encode([ex.request for _, ex in found])
        texts = [tool_text(m.tools[i]) for m, ex in found for i in (*ex.right, *ex.wrong)]
        sizes = [len(ex.right) + len(ex.wrong) for _, ex in found]
        result = []
        for (_, ex), request, tools in zip(
            found, requests, encode(texts).split(sizes), strict=True
        ):
            right = torch.zeros(len(tools), device=device)
            right[: len(ex.right)] = 1
            result.append((tools @ request, right))
        return result

    def precision(held: bool) -> float:
        test_rng, scores = random.Random(seed + 1), []
        model.eval()
        with torch.no_grad():
            for i in range(300):
                maker = makers[i % len(makers)]
                known = _servers(maker, held_out, held)
                [(close, right)] = closeness([(maker, maker.example(test_rng, known, shown=20))])
                order = close.argsort(descending=True)
                scores.append(_average_precision(right[order].cpu().numpy()))
        model.train()
        return float(np.mean(scores))

    report = {"seen, before": precision(False), "held out, before": precision(True)}
    steps = examples // batch
    optimizer = torch.optim.AdamW(model.parameters(), lr=rate, weight_decay=0.01)
    schedule = torch.optim.lr_scheduler.OneCycleLR(
        optimizer, max_lr=rate, total_steps=steps, pct_start=0.1
    )
    scaler = torch.amp.GradScaler(device, enabled=device == "cuda")
    for step in range(steps):
        maker = makers[step % len(makers)]
        known = _servers(maker, held_out, False)
        found = closeness([(maker, maker.example(rng, known, shown=20)) for _ in range(batch)])
        losses = [
            -(functional.log_softmax(20 * close, dim=0) * right).sum() / right.sum()
            for close, right in found
        ]
        loss: Any = torch.stack(losses).mean()
        optimizer.zero_grad()
        scaler.scale(loss).backward()
        scaler.unscale_(optimizer)
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        scaler.step(optimizer)
        scaler.update()
        schedule.step()
        if step % 100 == 0:
            print(f"step {step}/{steps}  loss {loss.item():.3f}", flush=True)
    report |= {"seen, after": precision(False), "held out, after": precision(True)}
    _export(model.to("cpu").eval(), tokenizer, folder, "selector")
    return report


def _export(
    model: Any, tokenizer: Any, folder: Path, name: str, second: list[str] | None = None
) -> None:
    """Both models use the same vocabulary, so they share one tokenizer file."""
    import torch
    from onnxruntime.quantization import QuantType, quantize_dynamic

    folder.mkdir(parents=True, exist_ok=True)
    tokenizer.backend_tokenizer.save(str(folder / "tokenizer.json"))
    names = ["input_ids", "attention_mask", "token_type_ids"]
    sample = tokenizer(["a request", "b"], second, padding=True, return_tensors="pt")
    full = folder / f"{name}-full.onnx"
    torch.onnx.export(
        model,
        tuple(sample[n] for n in names),
        str(full),
        input_names=names,
        output_names=["result"],
        dynamic_axes={n: {0: "texts", 1: "tokens"} for n in names},
        dynamo=False,
    )
    quantize_dynamic(str(full), str(folder / f"{name}.onnx"), weight_type=QuantType.QUInt8)
    full.unlink()
