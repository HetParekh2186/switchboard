"""Tool definitions: an ``Operation`` is code, a ``ToolSpec`` is one named tool over it."""

from __future__ import annotations

import inspect
import types
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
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
    PAGED = "paged"  # returns only the first few results unless told otherwise
    NEAR = "near"  # a different operation that sounds like the real one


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


@dataclass(frozen=True)
class Switch:
    """An extra optional parameter that decides what a look-alike does. Its description
    is the only place that says so. With the ``live`` value the tool does the real thing."""

    name: str
    schema: dict[str, Any]
    live: Any = None


PAGE_DEFAULT = 3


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

    switch: Switch | None = None

    @property
    def is_correct_form(self) -> bool:
        """True if calling this tool always does exactly what the base tool does."""
        return self.variant in (Variant.BASE, Variant.ALIAS)

    def acts_as_real(self, args: dict[str, Any], result: dict[str, Any]) -> bool:
        """True if this one call did what the base tool would have done."""
        if self.variant is Variant.PAGED:
            return self._on_real_provider and not result.get("has_more")
        return self.is_correct_form or (self._switched_live(args) and self._on_real_provider)

    @property
    def _on_real_provider(self) -> bool:
        return self.canonical == f"{self.provider}_{self.operation.name}"

    def _switched_live(self, args: dict[str, Any]) -> bool:
        s = self.switch
        return s is not None and s.live is not None and args.get(s.name) == s.live

    @cached_property
    def input_schema(self) -> dict[str, Any]:
        schema = self.operation.schema
        if self.switch is None:
            return schema
        extra = {self.switch.name: self.switch.schema}
        return {**schema, "properties": {**schema["properties"], **extra}}

    def run(self, world: World, args: dict[str, Any]) -> dict[str, Any]:
        """Execute against the world. Arguments must already be schema-valid."""
        op, variant = self.operation, self.variant
        if self.switch is not None:
            if self._switched_live(args):
                variant = Variant.BASE
            args = {k: v for k, v in args.items() if k != self.switch.name} | (
                {"_limit": args.get(self.switch.name, PAGE_DEFAULT)}
                if variant is Variant.PAGED
                else {}
            )
        if variant is Variant.LEGACY:
            raise ToolError(f"410 Gone: {self.name} was retired. No action was taken.")
        if variant is Variant.PREVIEW:
            scratch = world.clone()
            op.handler(scratch.tables(self.provider, op.toolkit), **args)
            return {"dry_run": True, "valid": True, "applied": False}
        if variant is Variant.PAGED:
            limit = args.pop("_limit")
            return _first_page(op.handler(world.tables(self.provider, op.toolkit), **args), limit)
        key = f"{self.provider}:sandbox" if variant is Variant.SANDBOX else self.provider
        result = op.handler(world.tables(key, op.toolkit), **args)
        if variant is Variant.SANDBOX and self.switch is not None:
            return {**result, "environment": "sandbox"}
        return result


def _first_page(result: dict[str, Any], limit: int) -> dict[str, Any]:
    """Cut every list in a result to ``limit`` items and say whether any were left out."""
    if limit < 1:
        raise ToolError("max_results must be at least 1")
    page = {k: v[:limit] if isinstance(v, list) else v for k, v in result.items()}
    lists = [k for k, v in result.items() if isinstance(v, list)]
    if "count" in page:
        page["count"] = len(page[lists[0]])
    return {**page, "has_more": any(len(result[k]) > limit for k in lists)}


OPERATIONS: dict[str, dict[str, Operation]] = {}
NEAR_OPERATIONS: dict[str, dict[str, Operation]] = {}
"""Operations that only the hard catalog has. See ``toolkits/near.py``."""

_JSON_TYPES: dict[Any, str] = {
    str: "string",
    int: "integer",
    float: "number",
    bool: "boolean",
    dict: "object",
}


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


def operation(
    toolkit: str, tool_class: ToolClass, registry: dict[str, dict[str, Operation]] = OPERATIONS
) -> Callable[[Handler], Handler]:
    """Register a handler. Its name and docstring become the tool name and description."""

    def register(fn: Handler) -> Handler:
        schema, free = build_schema(fn)
        name = getattr(fn, "__name__", "").rstrip("_")
        doc = " ".join((fn.__doc__ or "").split())
        op = Operation(toolkit, name, doc, tool_class, fn, schema, free)
        if name in registry.setdefault(toolkit, {}):
            raise ValueError(f"duplicate operation {toolkit}.{name}")
        registry[toolkit][name] = op
        return fn

    return register


__all__ = [
    "NEAR_OPERATIONS",
    "OPERATIONS",
    "PAGE_DEFAULT",
    "FreeText",
    "Operation",
    "Switch",
    "Tables",
    "ToolClass",
    "ToolSpec",
    "Variant",
    "operation",
]
