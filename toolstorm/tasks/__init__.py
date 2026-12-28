"""The ToolStorm task set."""

from __future__ import annotations

import random

import toolstorm.tasks.hard  # noqa: F401  (registers the hard templates)
from toolstorm.tasks.fixtures import make_world
from toolstorm.tasks.spec import GoldCall, Task, TaskTier
from toolstorm.tasks.templates import HARD_TEMPLATES, TEMPLATES, TemplateInfo

__all__ = ["GoldCall", "Task", "TaskTier", "load_tasks"]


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
    templates = {"core": TEMPLATES, "hard": HARD_TEMPLATES}[suite]
    return [task for info in templates for task in _instances(info)]
