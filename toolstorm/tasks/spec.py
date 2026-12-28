"""Task format, gold-sequence replay and the outcome API checkers are written in."""

from __future__ import annotations

import copy
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from toolstorm.tools.toolbox import CallRecord, Toolbox
from toolstorm.world import Row, World


class TaskTier(StrEnum):
    SINGLE = "single"
    CHAIN = "chain"
    LONG = "long"
    HARD = "hard"  # the hard suite: 4 to 60 calls with conditions and lookups


@dataclass(frozen=True)
class GoldCall:
    """One gold step. ``${2.url}`` in an argument is field ``url`` of step 2's result."""

    tool: str
    args: dict[str, Any]


class CheckFailed(Exception):
    pass


Predicate = Callable[[Any], bool]


class Outcome:
    """What changed in the world. A checker claims every change it expects;
    whatever is left unclaimed is a side effect nobody asked for, and fails the task."""

    def __init__(self, world: World) -> None:
        self._diff = copy.deepcopy(world.diff())
        self._answers = world.answers
        self._answer_claimed = False

    def _fail(self, message: str) -> None:
        raise CheckFailed(message)

    def created(self, table: str, count: int = 1) -> list[Row]:
        """Claim exactly ``count`` new rows."""
        delta = self._diff.get(table)
        rows = list(delta.added.values()) if delta else []
        if len(rows) != count:
            self._fail(f"{table}: expected {count} new rows, found {len(rows)}")
        if delta:
            delta.added.clear()
        return rows

    def created_at(self, table: str, key: str) -> Row:
        """Claim one new row with a known key."""
        delta = self._diff.get(table)
        if delta is None or key not in delta.added:
            raise CheckFailed(f"{table}: {key} was not created")
        return delta.added.pop(key)

    def deleted(self, table: str, key: str) -> None:
        delta = self._diff.get(table)
        if delta is None or key not in delta.removed:
            raise CheckFailed(f"{table}: {key} was not deleted")
        del delta.removed[key]

    def changed(self, table: str, key: str, **fields: Any) -> None:
        """Claim an edit that touched exactly these fields. Values may be predicates."""
        delta = self._diff.get(table)
        if delta is None or key not in delta.changed:
            raise CheckFailed(f"{table}: {key} was not changed")
        old, new = delta.changed.pop(key)
        touched = {f for f in old.keys() | new.keys() if old.get(f) != new.get(f)}
        if touched != set(fields):
            self._fail(f"{table}: {key} changed {sorted(touched)}, expected {sorted(fields)}")
        for name, want in fields.items():
            if not (want(new[name]) if callable(want) else new[name] == want):
                self._fail(f"{table}: {key}.{name} is {new[name]!r}")

    def answer(self, *expected: object) -> None:
        """The last submitted answer must be this set of items, in any order."""
        self._answer_claimed = True
        if not self._answers:
            self._fail("no answer was submitted")
        got, want = self._answers[-1], [str(item) for item in expected]
        if not same_items(got, want):
            self._fail(f"answer is {got}, expected {want}")

    def expect(self, condition: bool, message: str) -> None:
        if not condition:
            self._fail(message)

    def finish(self) -> None:
        for table, delta in self._diff.items():
            for kind in ("added", "removed", "changed"):
                keys = sorted(getattr(delta, kind))
                if keys:
                    self._fail(f"unexpected side effect: {table} {kind} {keys}")


def _normalize(item: str) -> str:
    return item.strip().strip("#").strip().lower()


def same_items(got: list[str], want: list[str]) -> bool:
    return sorted(map(_normalize, got)) == sorted(map(_normalize, want))


Checker = Callable[[Outcome], None]


@dataclass(frozen=True)
class Task:
    id: str
    template: str
    tier: TaskTier
    prompt: str
    gold: tuple[GoldCall, ...]
    checker: Checker
    initial: World = field(repr=False)

    def new_world(self) -> World:
        return self.initial.clone()

    def grade(self, world: World) -> str | None:
        """None if the final state is right, otherwise why it isn't."""
        outcome = Outcome(world)
        try:
            self.checker(outcome)
            outcome.finish()
        except CheckFailed as exc:
            return str(exc)
        return None


_REF = re.compile(r"\$\{(\d+)\.(\w+)\}")


def resolve(value: Any, results: list[dict[str, Any] | None]) -> Any:
    """Fill ``${step.field}`` references from earlier results."""

    def lookup(match: re.Match[str]) -> Any:
        step = int(match[1])
        result = results[step] if step < len(results) else None
        return (result or {}).get(match[2], "<missing>")

    if isinstance(value, str):
        whole = _REF.fullmatch(value)
        return lookup(whole) if whole else _REF.sub(lambda m: str(lookup(m)), value)
    if isinstance(value, list):
        return [resolve(v, results) for v in value]
    if isinstance(value, dict):
        return {k: resolve(v, results) for k, v in value.items()}
    return value


def replay(calls: list[tuple[int, GoldCall]], toolbox: Toolbox) -> list[CallRecord]:
    """Run gold calls. Each carries its original step index so references still line up."""
    results: list[dict[str, Any] | None] = [None] * (max((i for i, _ in calls), default=-1) + 1)
    records = []
    for index, call in calls:
        record = toolbox.call(call.tool, resolve(call.args, results))
        results[index] = record.content if record.ok else None
        records.append(record)
    return records
