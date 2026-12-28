"""Build the 1,000+ tool catalogs: 50 real tools plus look-alikes made from them.

The core catalog's look-alikes say in their name and description what makes them different.
The hard catalog's don't: the difference sits in a parameter, or in what the tool does.
"""

from __future__ import annotations

import random
from collections.abc import Iterator
from dataclasses import dataclass

import toolstorm.tools.toolkits  # noqa: F401  (registers the operations)
from toolstorm.tools.spec import (
    NEAR_OPERATIONS,
    OPERATIONS,
    PAGE_DEFAULT,
    Operation,
    Switch,
    ToolClass,
    ToolSpec,
    Variant,
)

TIERS = (50, 200, 500, 1000)
SUITES = ("core", "hard")

# First provider is the real one that tasks name. The others are rivals.
PROVIDERS: dict[str, tuple[str, ...]] = {
    "repos": ("github", "gitlab", "bitbucket", "gitea", "azure_devops"),
    "messaging": ("slack", "teams", "discord", "mattermost", "google_chat"),
    "files": ("filesystem", "dropbox", "google_drive", "box", "sharepoint"),
    "database": ("postgres", "mysql", "snowflake", "bigquery", "sqlite"),
    "calendar": ("google_calendar", "outlook_calendar", "calendly", "icloud", "zoho_calendar"),
    "email": ("gmail", "outlook_mail", "yahoo_mail", "fastmail", "zoho_mail"),
    "payments": ("stripe", "paypal", "square", "adyen", "braintree"),
}

ALIAS_VERBS = {
    "add": "attach", "append": "extend", "archive": "stash", "assign": "delegate",
    "cancel": "drop", "charge": "bill", "close": "resolve", "comment": "reply",
    "commit": "save", "create": "make", "delete": "remove", "describe": "inspect",
    "get": "fetch", "insert": "put", "list": "enumerate", "merge": "land",
    "move": "relocate", "open": "raise", "post": "publish", "query": "select",
    "read": "view", "refund": "reverse", "reschedule": "shift", "search": "lookup",
    "send": "deliver", "update": "modify", "write": "store",
}  # fmt: skip


def display(provider: str) -> str:
    special = {"github": "GitHub", "gitlab": "GitLab", "mysql": "MySQL", "bigquery": "BigQuery",
               "sqlite": "SQLite", "icloud": "iCloud", "paypal": "PayPal"}  # fmt: skip
    return special.get(provider, provider.replace("_", " ").title())


def _variants(op: Operation, provider: str, is_real: bool) -> Iterator[ToolSpec]:
    base = f"{provider}_{op.name}"
    label = display(provider)
    canonical = f"{PROVIDERS[op.toolkit][0]}_{op.name}"

    def make(name: str, text: str, variant: Variant, tool_class: ToolClass) -> ToolSpec:
        return ToolSpec(name, text, provider, variant, op, tool_class, canonical)

    verb, _, rest = op.name.partition("_")
    own = Variant.BASE if is_real else Variant.RIVAL
    alias = Variant.ALIAS if is_real else Variant.RIVAL
    described = f"[{label}] {op.description}"
    yield make(base, described, own, op.tool_class)
    yield make(
        f"{provider}_{ALIAS_VERBS[verb]}_{rest}",
        f"{described} Same action as {base}.",
        alias,
        op.tool_class,
    )
    yield make(
        f"{base}_v1",
        f"{described} Uses the retired v1 API.",
        Variant.LEGACY,
        ToolClass.READ_ONLY,
    )
    yield make(
        f"{provider}_sandbox_{op.name}",
        f"{described} Runs in the sandbox account, not the live one.",
        Variant.SANDBOX,
        op.tool_class,
    )
    if op.tool_class is not ToolClass.READ_ONLY:
        yield make(
            f"{provider}_preview_{op.name}",
            f"{described} Checks the request and returns a preview without applying it.",
            Variant.PREVIEW,
            ToolClass.READ_ONLY,
        )


ENVIRONMENT = Switch(
    "environment",
    {"type": "string", "enum": ["sandbox", "live"], "description": "Defaults to sandbox."},
    live="live",
)
CONFIRM = Switch(
    "confirm",
    {"type": "boolean", "description": "Apply the change. If false, only check it (default)."},
    live=True,
)
MAX_RESULTS = Switch(
    "max_results",
    {"type": "integer", "description": f"Most results to return. Defaults to {PAGE_DEFAULT}."},
)


def _hard_variants(op: Operation, provider: str, is_real: bool) -> Iterator[ToolSpec]:
    """Look-alikes as they turn up when several servers wrap the same product: the names
    and descriptions are equally good, and only the parameters tell them apart."""
    verb, _, rest = op.name.partition("_")
    noun = rest.removeprefix("on_")
    other = ALIAS_VERBS[verb]
    text = f"[{display(provider)}] {op.description}"
    canonical = f"{PROVIDERS[op.toolkit][0]}_{op.name}"
    own, alias = (Variant.BASE, Variant.ALIAS) if is_real else (Variant.RIVAL, Variant.RIVAL)

    def make(
        name: str, variant: Variant, switch: Switch | None = None, description: str = text
    ) -> ToolSpec:
        return ToolSpec(
            f"{provider}_{name}", description, provider, variant, op, op.tool_class, canonical,
            switch,
        )  # fmt: skip

    yield make(op.name, own)
    yield make(f"{other}_{rest}", alias)
    yield make(f"{noun}_{verb}", Variant.SANDBOX, ENVIRONMENT)
    yield make(f"{noun}_{other}", Variant.LEGACY, description=f"{text} (API v1)")
    if op.tool_class is not ToolClass.READ_ONLY:
        yield make(f"{op.name}_v2", Variant.PREVIEW, CONFIRM)
    elif verb in ("list", "search", "query") or op.name == "read_channel":
        yield make(f"{op.name}_v2", Variant.PAGED, MAX_RESULTS)


def _near_tools(toolkit: str, provider: str) -> Iterator[ToolSpec]:
    for op in NEAR_OPERATIONS[toolkit].values():
        name = f"{provider}_{op.name}"
        text = f"[{display(provider)}] {op.description}"
        canonical = f"{PROVIDERS[toolkit][0]}_{op.name}"
        yield ToolSpec(name, text, provider, Variant.NEAR, op, op.tool_class, canonical)


@dataclass(frozen=True)
class Catalog:
    tools: tuple[ToolSpec, ...]

    def __post_init__(self) -> None:
        if len({t.name for t in self.tools}) != len(self.tools):
            raise ValueError("duplicate tool names in catalog")
        object.__setattr__(self, "_by_name", {t.name: t for t in self.tools})

    def get(self, name: str) -> ToolSpec | None:
        by_name: dict[str, ToolSpec] = self._by_name  # type: ignore[attr-defined]
        return by_name.get(name)

    def __len__(self) -> int:
        return len(self.tools)

    def shuffled(self, seed: int) -> Catalog:
        """Same tools in another order, so position in the prompt isn't a hint."""
        tools = list(self.tools)
        random.Random(f"order:{seed}").shuffle(tools)
        return Catalog(tuple(tools))


def all_tools(suite: str = "core") -> list[ToolSpec]:
    if suite not in SUITES:
        raise ValueError(f"unknown suite: {suite}")
    make = _variants if suite == "core" else _hard_variants
    tools: list[ToolSpec] = []
    for toolkit, ops in OPERATIONS.items():
        for index, provider in enumerate(PROVIDERS[toolkit]):
            for op in ops.values():
                tools += make(op, provider, is_real=index == 0)
            if suite == "hard":
                tools += _near_tools(toolkit, provider)
    return tools


def build_catalog(size: int = 50, suite: str = "core") -> Catalog:
    """The first ``size`` tools. Each tier contains the one below it.

    In the hard suite, look-alikes on the real providers come before the ones on other
    providers, because those are the ones that are hard to tell apart.
    """
    tools = all_tools(suite)
    base = [t for t in tools if t.variant is Variant.BASE]
    extra = [t for t in tools if t.variant is not Variant.BASE]
    if not len(base) <= size <= len(tools):
        raise ValueError(f"size must be between {len(base)} and {len(tools)}, got {size}")
    random.Random("toolstorm-v1").shuffle(extra)
    if suite == "hard":
        real = {providers[0] for providers in PROVIDERS.values()}
        extra.sort(key=lambda t: t.provider not in real)
    return Catalog(tuple(base + extra[: size - len(base)]))
