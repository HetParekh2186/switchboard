"""Trains the reranker on the example requests of tool cards.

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
from switchboard.router.families import place_in_family
from switchboard.router.rerank import MAX_LENGTH, tool_text
from switchboard.router.search import Embedder
from switchboard.router.tools import ToolInfo

BASE = "cross-encoder/ms-marco-MiniLM-L6-v2"
BASE_REVISION = "233902d25c440f23af6f7d6e94d2946bac0bee0a"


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
        for index, place in enumerate(place_in_family(tools, embedder)):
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

    def servers(maker: ExampleMaker, held: bool) -> list[str]:
        return [s for s in maker.by_server if (s in held_out) == held]

    def precision(held: bool) -> float:
        test_rng, scores = random.Random(seed + 1), []
        model.eval()
        with torch.no_grad():
            for i in range(300):
                maker = makers[i % len(makers)]
                ex = maker.example(test_rng, servers(maker, held), shown=20)
                out, labels = logits([(maker, ex)])
                ranked = labels[out.argsort(descending=True)].cpu().numpy()
                hits = np.cumsum(ranked) / np.arange(1, len(ranked) + 1)
                scores.append(float((hits * ranked).sum() / ranked.sum()))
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
        known = servers(maker, False)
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
    _export(model.to("cpu").eval(), tokenizer, folder)
    return report


def _export(model: Any, tokenizer: Any, folder: Path) -> None:
    import torch
    from onnxruntime.quantization import QuantType, quantize_dynamic

    folder.mkdir(parents=True, exist_ok=True)
    tokenizer.backend_tokenizer.save(str(folder / "tokenizer.json"))
    names = ["input_ids", "attention_mask", "token_type_ids"]
    sample = tokenizer(["a request", "b"], ["a tool", "b"], padding=True, return_tensors="pt")
    model.config.return_dict = False
    full = folder / "model-full.onnx"
    torch.onnx.export(
        model,
        tuple(sample[n] for n in names),
        str(full),
        input_names=names,
        output_names=["logits"],
        dynamic_axes={n: {0: "pairs", 1: "tokens"} for n in names},
        dynamo=False,
    )
    quantize_dynamic(str(full), str(folder / "model.onnx"), weight_type=QuantType.QUInt8)
    full.unlink()
