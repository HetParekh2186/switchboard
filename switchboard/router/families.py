"""Groups tools that are versions of one another, so they don't crowd out other tools."""

from __future__ import annotations

from collections import defaultdict

import numpy as np

from switchboard.router.search import Embedder
from switchboard.router.tools import ToolInfo

SAME = 0.93
"""Cosine similarity from which two descriptions on one server say the same thing."""


def _parameters(tool: ToolInfo) -> set[str]:
    return set(tool.input_schema.get("properties", {}))


def _plainness(tool: ToolInfo) -> tuple[int, int, str]:
    """Sorts the least qualified version first: fewest parameters, then the shortest
    description. An extra parameter or remark usually says how a version is special."""
    return len(_parameters(tool)), len(tool.description), tool.name


def families(tools: list[ToolInfo], embedder: Embedder) -> tuple[list[int], list[int]]:
    """For each tool, how many plainer versions of it there are, and the index of the plainest.

    Two tools are versions of each other if they are on the same server, their descriptions
    mean the same, and one takes every parameter of the other.
    """
    vectors = embedder.embed([t.description for t in tools])
    by_server: dict[str, list[int]] = defaultdict(list)
    for index in sorted(range(len(tools)), key=lambda i: _plainness(tools[i])):
        by_server[tools[index].server].append(index)
    place, plainest = [0] * len(tools), list(range(len(tools)))
    for members in by_server.values():
        heads: list[int] = []
        size: dict[int, int] = {}
        for index in members:
            alike = vectors[heads] @ vectors[index] if heads else np.zeros(0)
            family = next(
                (
                    heads[h]
                    for h in np.argsort(-alike)
                    if alike[h] >= SAME
                    and _parameters(tools[heads[h]]) <= _parameters(tools[index])
                ),
                None,
            )
            if family is None:
                heads.append(index)
                size[index] = 1
            else:
                place[index], plainest[index] = size[family], family
                size[family] += 1
    return place, plainest


def counterparts(tools: list[ToolInfo], place: list[int]) -> list[list[int]]:
    """For each tool, the plainer tools for the same kind of thing, such as ``post_message``
    for ``schedule_message``: on the same server, with a name that ends in the same word, and
    with the same required parameters but fewer in all. Only the plainest version of each
    counts, so ``place`` comes from ``families``."""
    alike: dict[tuple[str, bool, str, tuple[str, ...]], list[int]] = defaultdict(list)
    for index, tool in enumerate(tools):
        required = tuple(sorted(tool.input_schema.get("required", [])))
        thing = " ".join(tool.own_words[-1:])
        alike[tool.server, tool.read_only, thing, required].append(index)
    found: list[list[int]] = [[] for _ in tools]
    for (*_, required), group in alike.items():
        for index in group if required else []:
            takes = _parameters(tools[index])
            found[index] = [i for i in group if not place[i] and _parameters(tools[i]) < takes]
    return found
