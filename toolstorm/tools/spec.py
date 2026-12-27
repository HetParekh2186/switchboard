"""Tool definitions: an ``Operation`` is code, a ``ToolSpec`` is one named tool over it."""

from __future__ import annotations

import inspect
import types
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated, Any, Union, get_args, get_origin, get_type_hints

from toolstorm.world import Tables, ToolError, World


class ToolClass(StrEnum):
    """How safe a retry is. The Phase 3 executor picks its retry rule from this."""

    READ_ONLY = "read_only"
    IDEMPOTENT = "idempotent"
    CHECKABLE = "checkable"
    UNCHECKABLE = "uncheckable"


class Variant(StrEnum):
    BASE = "base"  # the real tool
    ALIAS = "alias"  # another name, same effect: a correct pick
    LEGACY = "legacy"  # retired API version: always errors
    PREVIEW = "preview"  # validates and returns a dry run, changes nothing
    SANDBOX = "sandbox"  # same operation on a separate sandbox copy
    RIVAL = "rival"  # same operation on another provider


@dataclass(frozen=True)
class FreeText:
    """Marks a parameter whose wording is up to the agent, so it isn't exact-matched."""


Handler = Callable[..., dict[str, Any]]


@dataclass(frozen=True, eq=False)
class Operation:
    toolkit: str
    name: str
    description: str
    tool_class: ToolClass
    handler: Handler
    schema: dict[str, Any]
    free_text: frozenset[str]


@dataclass(frozen=True, eq=False)
class ToolSpec:
    name: str
    description: str
    provider: str
    variant: Variant
    operation: Operation
    tool_class: ToolClass
    canonical: str
    """Name of the base tool this one was made from."""

    @property
    def is_correct_form(self) -> bool:
        """True if calling this tool does exactly what the base tool does."""
        return self.variant in (Variant.BASE, Variant.ALIAS)

    @property
    def input_schema(self) -> dict[str, Any]:
        return self.operation.schema

    def run(self, world: World, args: dict[str, Any]) -> dict[str, Any]:
        """Execute against the world. Arguments must already be schema-valid."""
        op = self.operation
        if self.variant is Variant.LEGACY:
            raise ToolError(f"410 Gone: {self.name} was retired. No action was taken.")
        if self.variant is Variant.PREVIEW:
            scratch = world.clone()
            op.handler(scratch.tables(self.provider, op.toolkit), **args)
            return {"dry_run": True, "valid": True, "applied": False}
        key = f"{self.provider}:sandbox" if self.variant is Variant.SANDBOX else self.provider
        return op.handler(world.tables(key, op.toolkit), **args)


OPERATIONS: dict[str, dict[str, Operation]] = {}

_JSON_TYPES: dict[Any, str] = {str: "string", int: "integer", bool: "boolean", dict: "object"}


def _type_schema(hint: Any) -> dict[str, Any]:
    if get_origin(hint) in (Union, types.UnionType):
        hint = next(arg for arg in get_args(hint) if arg is not type(None))
    origin = get_origin(hint) or hint
    if origin is list:
        return {"type": "array", "items": _type_schema(get_args(hint)[0])}
    return {"type": _JSON_TYPES[origin]}


def build_schema(fn: Handler) -> tuple[dict[str, Any], frozenset[str]]:
    """JSON schema from a handler's ``Annotated[type, "description"]`` parameters."""
    hints = get_type_hints(fn, include_extras=True)
    properties: dict[str, Any] = {}
    required: list[str] = []
    free: set[str] = set()
    for name, param in list(inspect.signature(fn).parameters.items())[1:]:
        hint = hints[name]
        meta = hint.__metadata__ if get_origin(hint) is Annotated else ()
        prop = _type_schema(get_args(hint)[0] if meta else hint)
        for item in meta:
            if isinstance(item, str):
                prop["description"] = item
            elif isinstance(item, FreeText):
                free.add(name)
        properties[name] = prop
        if param.default is inspect.Parameter.empty:
            required.append(name)
    schema = {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": False,
    }
    return schema, frozenset(free)


def operation(toolkit: str, tool_class: ToolClass) -> Callable[[Handler], Handler]:
    """Register a handler. Its name and docstring become the tool name and description."""

    def register(fn: Handler) -> Handler:
        schema, free = build_schema(fn)
        name = getattr(fn, "__name__", "").rstrip("_")
        doc = " ".join((fn.__doc__ or "").split())
        op = Operation(toolkit, name, doc, tool_class, fn, schema, free)
        if name in OPERATIONS.setdefault(toolkit, {}):
            raise ValueError(f"duplicate operation {toolkit}.{name}")
        OPERATIONS[toolkit][name] = op
        return fn

    return register


__all__ = [
    "OPERATIONS",
    "FreeText",
    "Operation",
    "Tables",
    "ToolClass",
    "ToolSpec",
    "Variant",
    "operation",
]
