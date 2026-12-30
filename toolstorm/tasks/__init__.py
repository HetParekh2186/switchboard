"""The ToolStorm task set."""

from __future__ import annotations

import random

import toolstorm.tasks.hard
import toolstorm.tasks.hard_dev
import toolstorm.tasks.hard_dev2  # noqa: F401  (all three register their templates)
from toolstorm.tasks.fixtures import make_world
from toolstorm.tasks.spec import GoldCall, Task, TaskTier
from toolstorm.tasks.templates import (
    HARD_DEV2_TEMPLATES,
    HARD_DEV_TEMPLATES,
    HARD_TEMPLATES,
    TEMPLATES,
    TemplateInfo,
)

__all__ = ["CATALOG_OF", "GoldCall", "Task", "TaskTier", "load_tasks"]

_TEMPLATES = {
    "core": TEMPLATES,
    "hard": HARD_TEMPLATES,
    "hard-dev": HARD_DEV_TEMPLATES,
    "hard-dev-2": HARD_DEV2_TEMPLATES,
}
CATALOG_OF = {"core": "core", "hard": "hard", "hard-dev": "hard", "hard-dev-2": "hard"}
"""The tool catalog each task set runs against."""


def _instances(info: TemplateInfo) -> list[Task]:
    tasks: list[Task] = []
    seen: set[str] = set()
    for attempt in range(info.count * 50):
        rng = random.Random(f"toolstorm-v1:{info.name}:{attempt}")
        world = make_world(rng)
        draft = info.build(rng, world)
        # Some hard prompts are fixed: there, only the data and so the solution differ.
        key = draft.prompt + (repr(draft.gold) if info.tier is TaskTier.HARD else "")
        if key in seen:
            continue
        seen.add(key)
        tasks.append(
            Task(
                id=f"{info.name}-{len(tasks) + 1:02}",
                template=info.name,
                tier=info.tier,
                prompt=draft.prompt,
                gold=tuple(draft.gold),
                checker=draft.check,
                initial=world,
            )
        )
        if len(tasks) == info.count:
            return tasks
    raise ValueError(f"template {info.name} cannot produce {info.count} distinct tasks")


def load_tasks(suite: str = "core") -> list[Task]:
    """All tasks of a suite, identical on every machine."""
    return [task for info in _TEMPLATES[suite] for task in _instances(info)]
