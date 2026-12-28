"""The simulated world that tools act on and checkers grade.

State is plain JSON: ``state[provider][table][row_key] -> row``. Every provider of a
toolkit (GitHub, GitLab, ...) starts from the same fixture but keeps its own state, so
calling a look-alike tool leaves a visible change in the wrong place.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any

Row = dict[str, Any]
Tables = dict[str, dict[str, Row]]


class ToolError(Exception):
    """A tool refused the call. Tools must raise before they change any state."""


def next_id(table: dict[str, Row], prefix: str) -> str:
    """Return the next free ``prefix_N`` key, so IDs are the same on every run."""
    used = [int(key.rsplit("_", 1)[1]) for key in table if key.startswith(f"{prefix}_")]
    return f"{prefix}_{max(used, default=0) + 1}"


def require(table: dict[str, Row], key: str, what: str) -> Row:
    if key not in table:
        raise ToolError(f"{what} not found: {key}")
    return table[key]


@dataclass(frozen=True)
class TableDiff:
    added: dict[str, Row]
    removed: dict[str, Row]
    changed: dict[str, tuple[Row, Row]]


@dataclass
class World:
    """Fixture per toolkit, plus the live state of each provider that was touched."""

    fixture: dict[str, Tables]
    state: dict[str, Tables] = field(default_factory=dict)
    toolkit_of: dict[str, str] = field(default_factory=dict)
    answers: list[list[str]] = field(default_factory=list)

    def tables(self, provider: str, toolkit: str) -> Tables:
        """Live tables for a provider, copied from the fixture on first use."""
        if provider not in self.state:
            self.state[provider] = copy.deepcopy(self.fixture[toolkit])
            self.toolkit_of[provider] = toolkit
        return self.state[provider]

    def clone(self) -> World:
        """An independent copy. The fixture is shared, because nothing changes it after
        the task is built."""
        return World(
            self.fixture,
            copy.deepcopy(self.state),
            dict(self.toolkit_of),
            copy.deepcopy(self.answers),
        )

    def diff(self) -> dict[str, TableDiff]:
        """Everything that differs from the fixture, keyed ``provider/table``."""
        out: dict[str, TableDiff] = {}
        for provider, tables in self.state.items():
            base = self.fixture[self.toolkit_of[provider]]
            for name in base.keys() | tables.keys():
                old, new = base.get(name, {}), tables.get(name, {})
                delta = TableDiff(
                    added={k: new[k] for k in new if k not in old},
                    removed={k: old[k] for k in old if k not in new},
                    changed={k: (old[k], new[k]) for k in new if k in old and old[k] != new[k]},
                )
                if delta.added or delta.removed or delta.changed:
                    out[f"{provider}/{name}"] = delta
        return out
