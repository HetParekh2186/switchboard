"""Writes tool cards for the benchmark's catalogs with Claude, within a budget."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
from threading import Lock
from typing import Any

from switchboard.router.cards import SCHEMA, SYSTEM, Batch, ToolCard, batches, card_key
from toolstorm.recall import tool_info
from toolstorm.runner.models import PRICES, Usage, cost_usd
from toolstorm.tools import build_catalog

MODEL = "claude-haiku-5-5"
CARDS = Path(__file__).parent / "cards" / f"{MODEL}.jsonl"
MAX_TOKENS = 8_000


def load_cards(path: Path = CARDS) -> dict[str, ToolCard]:
    if not path.exists():
        return {}
    cards = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        entry = json.loads(line)
        raw = entry["card"]
        cards[entry["key"]] = ToolCard(**{**raw, "requests": tuple(raw["requests"])})
    return cards


class CardWriter:
    """Saves each reply as it arrives, so a stopped run continues where it was."""

    def __init__(self, client: Any, budget_usd: float, path: Path = CARDS) -> None:
        self.client, self.budget_usd, self.path = client, budget_usd, path
        self.spent_usd = 0.0
        self.problems: list[str] = []
        self._reserved = 0.0
        self._lock = Lock()

    def _worst_case(self, batch: Batch) -> float:
        price_in, price_out, _ = PRICES[MODEL]
        prompt = len(SYSTEM) + len(json.dumps(SCHEMA)) + len(batch.prompt)
        # Two characters per token is far more tokens than English or JSON really takes.
        return (prompt / 2 * price_in + MAX_TOKENS * price_out) / 1_000_000

    def write(self, batch: Batch) -> None:
        worst = self._worst_case(batch)
        with self._lock:
            if self.spent_usd + self._reserved + worst > self.budget_usd:
                self.problems.append("budget reached")
                return
            self._reserved += worst
        cost = worst  # if the call fails midway, assume the worst
        cards: dict[str, ToolCard] = {}
        problem = ""
        try:
            response = self.client.messages.create(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                system=SYSTEM,
                output_config={
                    "effort": "low",
                    "format": {"type": "json_schema", "schema": SCHEMA},
                },
                messages=[{"role": "user", "content": batch.prompt}],
            )
            used = response.usage
            cost = cost_usd(MODEL, Usage(used.input_tokens, used.output_tokens))
            if response.stop_reason == "end_turn":
                cards = batch.parse("".join(b.text for b in response.content if b.type == "text"))
                if len(cards) < len(batch.tools):
                    problem = f"{len(batch.tools) - len(cards)} cards missing"
            else:
                problem = f"stopped: {response.stop_reason}"
        except Exception as error:  # one bad reply must not lose the others
            problem = f"{type(error).__name__}: {error}"
        with self._lock:
            self._reserved -= worst
            self.spent_usd += cost
            if problem:
                self.problems.append(f"{batch.tools[0].server}: {problem}")
            self._save(batch, cards)

    def _save(self, batch: Batch, cards: dict[str, ToolCard]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        names = {card_key(t): t.name for t in batch.tools}
        with self.path.open("a", encoding="utf-8", newline="\n") as out:
            for key, card in cards.items():
                entry = {"key": key, "tool": names[key], "card": asdict(card)}
                out.write(json.dumps(entry, ensure_ascii=False) + "\n")


def write_cards(
    suite: str, size: int, writer: CardWriter, limit: int | None = None, workers: int = 16
) -> int:
    """Write the missing cards of a catalog. Returns how many are still missing."""
    tools = [tool_info(s) for s in build_catalog(size, suite).tools]
    todo = batches(tools, set(load_cards(writer.path)))
    if limit is not None:  # an even spread over the servers
        todo = todo[:: max(1, len(todo) // limit)][:limit]
    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(writer.write, todo))
    done = load_cards(writer.path)
    return sum(card_key(t) not in done for t in tools)
