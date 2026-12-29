"""Which tool usually comes next, learned from runs that succeeded."""

from __future__ import annotations

import itertools
from collections import Counter, defaultdict
from collections.abc import Iterable


class CoUsageGraph:
    """An edge from A to B is weighted by how often B was the next different tool after A."""

    def __init__(self, traces: Iterable[list[str]] = ()) -> None:
        self._next: dict[str, Counter[str]] = defaultdict(Counter)
        for trace in traces:
            self.add(trace)

    def add(self, trace: list[str]) -> None:
        steps = [t for i, t in enumerate(trace) if i == 0 or t != trace[i - 1]]
        for a, b in itertools.pairwise(steps):
            self._next[a][b] += 1

    def after(self, tool: str) -> dict[str, float]:
        """Probability of each next tool. Rarely seen tools get smaller numbers."""
        seen = self._next.get(tool)
        if not seen:
            return {}
        total = sum(seen.values())
        return {b: n / (total + 1) for b, n in seen.items()}
