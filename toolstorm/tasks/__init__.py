"""The ToolStorm task set."""

from __future__ import annotations

import random

from toolstorm.tasks.fixtures import make_world
from toolstorm.tasks.spec import GoldCall, Task, TaskTier
from toolstorm.tasks.templates import TEMPLATES, TemplateInfo

__all__ = ["GoldCall", "Task", "TaskTier", "load_tasks"]


def _instances(info: TemplateInfo) -> list[Task]:
    tasks: list[Task] = []
    prompts: set[str] = set()
    for attempt in range(info.count * 50):
        rng = random.Random(f"toolstorm-v1:{info.name}:{attempt}")
        world = make_world(rng)
        draft = info.build(rng, world)
        if draft.prompt in prompts:
            continue
        prompts.add(draft.prompt)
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
    raise ValueError(f"template {info.name} cannot produce {info.count} distinct prompts")


def load_tasks() -> list[Task]:
    """All tasks, identical on every machine."""
    return [task for info in TEMPLATES for task in _instances(info)]
