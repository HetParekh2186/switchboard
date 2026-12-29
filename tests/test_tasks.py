from collections import Counter
from dataclasses import replace

import pytest

from toolstorm.tasks import Task, TaskTier, load_tasks
from toolstorm.tasks.spec import CheckFailed, Outcome, replay, resolve
from toolstorm.tasks.verify import verify_task
from toolstorm.tools import Catalog, build_catalog
from toolstorm.tools.catalog import all_tools
from toolstorm.tools.toolbox import Toolbox

TASKS = load_tasks()
FULL = Catalog(tuple(all_tools()))
BY_ID = {t.id: t for t in TASKS}


def test_phase_1_task_counts() -> None:
    assert Counter(t.tier for t in TASKS) == {
        TaskTier.SINGLE: 80,
        TaskTier.CHAIN: 84,
        TaskTier.LONG: 36,
    }
    assert len(BY_ID) == len({t.prompt for t in TASKS}) == 200


def test_tasks_are_identical_on_every_load() -> None:
    for a, b in zip(TASKS, load_tasks(), strict=True):
        assert (a.id, a.prompt, a.gold, a.initial) == (b.id, b.prompt, b.gold, b.initial)


def test_gold_lengths_match_their_tier() -> None:
    for task in TASKS:
        if task.tier is TaskTier.CHAIN:
            assert 3 <= len(task.gold) <= 8, task.id
        if task.tier is TaskTier.LONG:
            assert len(task.gold) >= 20, task.id


@pytest.mark.parametrize("task", TASKS, ids=lambda t: t.id)
def test_checker_accepts_reference_and_rejects_broken(task: Task) -> None:
    assert verify_task(task, FULL) == []


def test_verifier_catches_a_checker_that_accepts_everything() -> None:
    task = BY_ID["close-one-issue-01"]
    lax = Task(task.id, task.template, task.tier, task.prompt, task.gold,
               lambda o: o._diff.clear(), task.initial)  # fmt: skip
    solutions = {p.solution for p in verify_task(lax, FULL)}
    assert "does nothing" in solutions
    assert any("wrong provider" in s for s in solutions)


def test_unrequested_side_effect_fails_the_task() -> None:
    task = BY_ID["close-one-issue-01"]
    box = Toolbox(task.new_world(), build_catalog(50))
    box.call(task.gold[0].tool, task.gold[0].args)
    assert task.grade(box.world) is None
    box.call("slack_post_message", {"channel": "eng", "text": "Closed it!"})
    assert "unexpected side effect" in (task.grade(box.world) or "")


def test_answers_ignore_order_and_hash_signs() -> None:
    world = TASKS[0].new_world()
    world.answers.append(["#7", " 12"])
    Outcome(world).answer(12, 7)
    with pytest.raises(CheckFailed):
        Outcome(world).answer(12)


def test_resolve_keeps_types_and_marks_missing_steps() -> None:
    results = [{"n": 4}, None]
    assert resolve({"a": "${0.n}", "b": ["#${0.n}"]}, results) == {"a": 4, "b": ["#4"]}
    assert resolve("${1.n}", results) == "<missing>"


WRITES = [
    t
    for t in [*TASKS, *load_tasks("hard"), *load_tasks("hard-dev"), *load_tasks("hard-dev-2")]
    if any("content" in c.args for c in t.gold)
]


@pytest.mark.parametrize("ending", ["", "\n"])
def test_a_trailing_newline_never_decides_a_task(ending: str) -> None:
    assert len(WRITES) == 82
    for task in WRITES:
        gold = [
            replace(c, args={**c.args, "content": c.args["content"].rstrip("\n") + ending})
            if "content" in c.args
            else c
            for c in task.gold
        ]
        box = Toolbox(task.new_world(), build_catalog(50))
        replay(list(enumerate(gold)), box)
        assert task.grade(box.world) is None, task.id


def test_required_details_may_be_in_the_email_subject() -> None:
    task = BY_ID["bill-customer-01"]
    args = task.gold[2].args
    mail = replace(task.gold[2], args={**args, "subject": args["body"], "body": "See above."})
    box = Toolbox(task.new_world(), build_catalog(50))
    replay(list(enumerate([*task.gold[:2], mail])), box)
    assert task.grade(box.world) is None


def test_a_prescribed_subject_is_checked() -> None:
    task = BY_ID["send-one-email-01"]
    box = Toolbox(task.new_world(), build_catalog(50))
    box.call("gmail_send_email", {**task.gold[0].args, "subject": "Something else"})
    assert task.grade(box.world) == "wrong subject"
