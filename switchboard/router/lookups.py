"""Finds the lookups a tool depends on, which requests rarely mention.

"Refund their last payment" names one action, but refund_payment needs a payment_id, so
the agent has to list payments first, and that needs a customer_id. The parameters say so.
"""

from __future__ import annotations

from collections import defaultdict

from switchboard.router.tools import ToolInfo, words


def lookups(tools: list[ToolInfo]) -> list[list[int]]:
    """For each tool, the read-only tools on its server that can find what it works on."""
    readers: dict[str, list[int]] = defaultdict(list)
    for index, tool in enumerate(tools):
        if tool.read_only:
            readers[tool.server].append(index)
    found = []
    for index, tool in enumerate(tools):
        needs = _needs(tool)
        found.append(
            [r for r in readers[tool.server] if r != index and needs & set(tools[r].own_words)]
        )
    return found


def follow_ups(tools: list[ToolInfo], needed: list[list[int]]) -> list[list[int]]:
    """For each tool, the read-only tools that take an ID it can find. Searching emails, for
    example, returns IDs to read them by."""
    found: list[list[int]] = [[] for _ in tools]
    for index, readers in enumerate(needed):
        for reader in readers if tools[index].read_only else []:
            found[reader].append(index)
    return found


def _needs(tool: ToolInfo) -> set[str]:
    """What the tool works on: the things its required IDs point to and, if it changes
    something, the things in its name."""
    required = tool.input_schema.get("required", [])
    things = {w for p in required if p.endswith("_id") for w in words(p[:-3].replace("_", " "))}
    return things if tool.read_only else things | set(tool.own_words[1:])
