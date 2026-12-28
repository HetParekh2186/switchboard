"""Validates and runs tool calls against a world, and logs each one."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from jsonschema import Draft202012Validator

from toolstorm.tools.catalog import Catalog
from toolstorm.tools.spec import ToolSpec
from toolstorm.world import ToolError, World

SUBMIT_ANSWER = "submit_answer"
SUBMIT_DESCRIPTION = (
    "Record the final answer to the user's question. Use it only when the task asks for an answer."
)
SUBMIT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "answer": {
            "type": "array",
            "items": {"type": "string"},
            "description": "The answer, one item per string. No extra words.",
        }
    },
    "required": ["answer"],
    "additionalProperties": False,
}


@dataclass(frozen=True)
class CallRecord:
    name: str
    args: dict[str, Any]
    ok: bool
    content: dict[str, Any]
    spec: ToolSpec | None
    schema_ok: bool = True


@lru_cache(maxsize=4096)
def _validator(spec: ToolSpec) -> Draft202012Validator:
    return Draft202012Validator(spec.input_schema)


@dataclass
class Toolbox:
    world: World
    catalog: Catalog
    calls: list[CallRecord] = field(default_factory=list)

    def call(self, name: str, args: dict[str, Any]) -> CallRecord:
        record = self._dispatch(name, args)
        self.calls.append(record)
        return record

    def refuse(self, name: str, args: dict[str, Any], reason: str) -> CallRecord:
        """Log a call that must not run."""
        record = CallRecord(name, args, False, {"error": f"{reason}: {name}"}, None)
        self.calls.append(record)
        return record

    def _dispatch(self, name: str, args: dict[str, Any]) -> CallRecord:
        spec = self.catalog.get(name)
        if name == SUBMIT_ANSWER:
            validator = Draft202012Validator(SUBMIT_SCHEMA)
        elif spec is None:
            return CallRecord(name, args, False, {"error": f"Unknown tool: {name}"}, None)
        else:
            validator = _validator(spec)
        problems = [e.message for e in validator.iter_errors(args)]
        if problems:
            error = {"error": "Invalid arguments: " + "; ".join(problems)}
            return CallRecord(name, args, False, error, spec, schema_ok=False)
        if spec is None:
            self.world.answers.append(list(args["answer"]))
            return CallRecord(name, args, True, {"recorded": True}, None)
        try:
            return CallRecord(name, args, True, spec.run(self.world, args), spec)
        except ToolError as exc:
            return CallRecord(name, args, False, {"error": str(exc)}, spec)
