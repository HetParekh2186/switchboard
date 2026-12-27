import json
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from toolstorm.tasks import load_tasks
from toolstorm.tools import TIERS, Catalog, Variant, build_catalog
from toolstorm.tools.catalog import all_tools
from toolstorm.tools.toolbox import SUBMIT_ANSWER, Toolbox

TASKS = load_tasks()
FULL = Catalog(tuple(all_tools()))


def example_args() -> dict[str, dict[str, Any]]:
    """One set of working arguments per operation, taken from first steps of gold runs."""
    found: dict[str, dict[str, Any]] = {}
    for task in TASKS:
        call = task.gold[0]
        found.setdefault(call.tool, {"task": task, "args": call.args})
    return found


def test_tiers_are_nested_and_exact() -> None:
    previous: set[str] = set()
    for size in TIERS:
        names = {t.name for t in build_catalog(size).tools}
        assert len(names) == size
        assert previous <= names
        previous = names


def test_first_tier_is_only_real_tools() -> None:
    assert all(t.variant is Variant.BASE for t in build_catalog(50).tools)


def test_shuffle_is_seeded_and_keeps_every_tool() -> None:
    catalog = build_catalog(200)
    names = [t.name for t in catalog.shuffled(1).tools]
    assert names == [t.name for t in catalog.shuffled(1).tools]
    assert names != [t.name for t in catalog.shuffled(2).tools]
    assert set(names) == {t.name for t in catalog.tools}


def test_names_fit_the_api_limit_and_params_are_described() -> None:
    for tool in FULL.tools:
        assert len(tool.name) <= 64 and tool.name.replace("_", "").isalnum()
        for prop in tool.input_schema["properties"].values():
            assert prop["description"]


@pytest.mark.parametrize("name", sorted(set(example_args()) - {SUBMIT_ANSWER}))
def test_variants_behave_as_described(name: str) -> None:
    example = example_args()[name]
    for tool in (t for t in FULL.tools if t.canonical == name):
        box = Toolbox(example["task"].new_world(), FULL)
        record = box.call(tool.name, example["args"])
        touched = {table.split("/")[0] for table in box.world.diff()}
        if tool.variant is Variant.LEGACY:
            assert not record.ok and not touched
        elif tool.variant is Variant.PREVIEW:
            assert record.ok and record.content["dry_run"] and not touched
        elif tool.variant is Variant.SANDBOX:
            assert touched <= {f"{tool.provider}:sandbox"}
        else:
            assert record.ok
            assert touched <= {tool.provider}


def test_schema_errors_and_unknown_tools_are_reported_not_raised() -> None:
    box = Toolbox(TASKS[0].new_world(), build_catalog(50))
    bad = box.call("github_close_issue", {"repo": "acme/api", "number": "7"})
    assert not bad.ok and not bad.schema_ok
    assert "Unknown tool" in box.call("nope", {}).content["error"]
    assert not box.world.diff()


JSON_VALUES = {
    "string": st.sampled_from(["acme/api", "main", "eng", "maya", "cus_1", "evt_1", "orders", "x"]),
    "integer": st.integers(-5, 70),
    "object": st.dictionaries(st.sampled_from(["id", "status", "bogus"]), st.integers(0, 9)),
    "array": st.lists(st.sampled_from(["bug", "maya"]), max_size=2),
}


@settings(max_examples=300, deadline=None)
@given(data=st.data())
def test_failed_calls_never_change_the_world(data: st.DataObject) -> None:
    tool = data.draw(st.sampled_from(build_catalog(50).tools))
    args = {
        name: data.draw(JSON_VALUES[prop["type"]])
        for name, prop in tool.input_schema["properties"].items()
    }
    box = Toolbox(TASKS[0].new_world(), FULL)
    record = box.call(tool.name, args)
    json.dumps(record.content)
    if not record.ok:
        assert not box.world.diff()
