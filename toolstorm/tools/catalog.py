"""Build the 1,000+ tool catalog: 50 real tools plus look-alikes made from them."""

from __future__ import annotations

import random
from collections.abc import Iterator
from dataclasses import dataclass

import toolstorm.tools.toolkits  # noqa: F401  (registers the operations)
from toolstorm.tools.spec import OPERATIONS, Operation, ToolClass, ToolSpec, Variant

TIERS = (50, 200, 500, 1000)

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


def all_tools() -> list[ToolSpec]:
    return [
        spec
        for toolkit, ops in OPERATIONS.items()
        for index, provider in enumerate(PROVIDERS[toolkit])
        for op in ops.values()
        for spec in _variants(op, provider, is_real=index == 0)
    ]


def build_catalog(size: int = 50) -> Catalog:
    """The first ``size`` tools. Each tier contains the one below it."""
    tools = all_tools()
    base = [t for t in tools if t.variant is Variant.BASE]
    extra = [t for t in tools if t.variant is not Variant.BASE]
    if not len(base) <= size <= len(tools):
        raise ValueError(f"size must be between {len(base)} and {len(tools)}, got {size}")
    random.Random("toolstorm-v1").shuffle(extra)
    return Catalog(tuple(base + extra[: size - len(base)]))
