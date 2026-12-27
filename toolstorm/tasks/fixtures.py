"""Seeded starting data for the simulated world."""

from __future__ import annotations

import random
from typing import Any

from toolstorm.world import Row, Tables, World

PEOPLE = ("maya", "omar", "lena", "raj", "ines", "kofi", "tess", "yuki")
REPOS = ("acme/api", "acme/web", "acme/billing", "acme/infra")
CHANNELS = ("eng", "support", "finance", "releases", "incidents", "random")
LABELS = ("bug", "docs", "perf", "security", "chore")
SERVICES = (
    "auth", "billing", "catalog", "email", "gateway", "inventory",
    "metrics", "orders", "payments", "search", "shipping", "users",
)  # fmt: skip
CUSTOMERS = ("Northwind", "Globex", "Initech", "Umbra", "Hooli", "Vandelay")
FLAGS = ("new_checkout", "dark_mode", "fast_search", "bulk_export", "smart_retry")
PLANS = ("free", "team", "enterprise")
MEETINGS = (
    "Sprint planning", "Design review", "Budget sync", "Incident retro",
    "Hiring panel", "Roadmap review", "Vendor call", "Security audit",
)  # fmt: skip
_PARTS = (
    "Login page",
    "Export job",
    "Webhook handler",
    "Search index",
    "Rate limiter",
    "Settings form",
)
_FAULTS = (
    "times out",
    "drops the last row",
    "shows a blank screen",
    "retries forever",
    "leaks memory",
)


def customer_email(name: str) -> str:
    return f"billing@{name.lower()}.test"


def _repos(rng: random.Random) -> Tables:
    issues: dict[str, Row] = {}
    branches: dict[str, Row] = {}
    pulls: dict[str, Row] = {}
    for repo in REPOS:
        number = rng.randint(3, 60)
        titles = rng.sample([f"{p} {f}" for p in _PARTS for f in _FAULTS], 8)
        for index, title in enumerate(titles):
            issues[f"{repo}#{number}"] = {
                "repo": repo,
                "number": number,
                "title": title,
                "body": f"Seen in production. {title}.",
                "state": "open" if index < 5 else "closed",
                "labels": sorted(rng.sample(LABELS, rng.randint(1, 2))),
                "assignee": rng.choice([None, *PEOPLE]),
                "comments": [],
            }
            number += rng.randint(1, 3)
        files = {
            "README.md": f"# {repo}\n",
            "VERSION": f"{rng.randint(1, 4)}.{rng.randint(0, 9)}.{rng.randint(0, 9)}\n",
            "config/settings.yaml": f"timeout: {rng.choice([10, 20, 30])}\nretries: 3\n",
        }
        branches[f"{repo}@main"] = {
            "repo": repo,
            "name": "main",
            "files": files,
            "commits": ["Initial commit"],
        }
        head = f"fix-{rng.choice(('cache', 'timeout', 'layout', 'auth'))}"
        branches[f"{repo}@{head}"] = {
            "repo": repo,
            "name": head,
            "files": {**files, "src/fix.py": "FIXED = True\n"},
            "commits": ["Initial commit", "Apply fix"],
        }
        pulls[f"{repo}!{number}"] = {
            "repo": repo,
            "number": number,
            "title": f"Fix {head.removeprefix('fix-')}",
            "body": "",
            "head": head,
            "base": "main",
            "state": "open",
        }
    return {
        "repos": {r: {"name": r, "default_branch": "main"} for r in REPOS},
        "issues": issues,
        "branches": branches,
        "pulls": pulls,
    }


def _messaging(rng: random.Random) -> Tables:
    lines = ("Morning all", "Deploy is done", "Can someone review my change?", "Lunch at noon?",
             "Dashboards look normal", "Reminder: update your tickets")  # fmt: skip
    messages: dict[str, Row] = {}
    for channel in CHANNELS:
        for line in rng.sample(lines, 3):
            messages[f"msg_{len(messages) + 1}"] = {
                "to": f"#{channel}",
                "from": rng.choice(PEOPLE),
                "text": line,
                "reactions": [],
            }
    return {
        "channels": {c: {"name": c, "topic": f"All about {c}"} for c in CHANNELS},
        "users": {p: {"name": p} for p in PEOPLE},
        "messages": messages,
    }


def _files(rng: random.Random) -> Tables:
    files = {
        f"/services/{s}/config.yaml": (
            f"service: {s}\nlog_level: {rng.choice(['debug', 'info'])}\n"
            f"timeout: {rng.randint(5, 60)}\nreplicas: {rng.randint(1, 6)}\n"
        )
        for s in SERVICES
    }
    for note in ("onboarding", "retro", "roadmap", "vendors", "ideas", "offsite"):
        files[f"/notes/{note}.md"] = f"# {note.title()}\nOwner: {rng.choice(PEOPLE)}\n"
    for month in ("oct", "nov", "dec"):
        files[f"/reports/{month}.csv"] = f"region,total\nus,{rng.randint(100, 900)}\n"
    return {"files": {path: {"content": text} for path, text in files.items()}}


def _database(rng: random.Random) -> Tables:
    tables: dict[str, list[str]] = {
        "customers": ["id", "name", "email", "plan", "region"],
        "orders": ["id", "customer_id", "status", "total_cents"],
        "feature_flags": ["id", "name", "enabled"],
    }
    rows: dict[str, dict[str, Any]] = {}
    for i, name in enumerate(CUSTOMERS, 1):
        rows[f"customers/{i}"] = {
            "id": i,
            "name": name,
            "email": customer_email(name),
            "plan": rng.choice(PLANS),
            "region": rng.choice(["us", "eu", "apac"]),
        }
    for i in range(1, 25):
        rows[f"orders/{i}"] = {
            "id": i,
            "customer_id": rng.randint(1, len(CUSTOMERS)),
            "status": rng.choice(["pending", "shipped", "returned"]),
            "total_cents": rng.randint(10, 900) * 100,
        }
    for i, flag in enumerate(rng.sample(FLAGS, len(FLAGS)), 1):
        rows[f"feature_flags/{i}"] = {"id": i, "name": flag, "enabled": False}
    return {"tables": {t: {"columns": c} for t, c in tables.items()}, "rows": rows}


def _calendar(rng: random.Random) -> Tables:
    return {
        "events": {
            f"evt_{i}": {
                "title": title,
                "date": f"2027-01-{rng.randint(4, 8):02}",
                "start": f"{rng.randint(9, 16):02}:{rng.choice(['00', '30'])}",
                "attendees": sorted(rng.sample(PEOPLE, 3)),
                "status": "confirmed",
            }
            for i, title in enumerate(rng.sample(MEETINGS, len(MEETINGS)), 1)
        }
    }


def _email(rng: random.Random) -> Tables:
    subjects = ("Contract renewal", "Invoice question", "Office move", "Travel receipts",
                "Conference badge", "New laptop")  # fmt: skip
    return {
        "emails": {
            f"em_{i}": {
                "folder": "inbox",
                "from": f"{rng.choice(PEOPLE)}@acme.test",
                "to": "agent@acme.test",
                "subject": subject,
                "body": f"Hi, a quick note about: {subject.lower()}. Thanks!",
            }
            for i, subject in enumerate(rng.sample(subjects, len(subjects)), 1)
        }
    }


def _payments(rng: random.Random) -> Tables:
    customers: dict[str, Row] = {}
    invoices: dict[str, Row] = {}
    payments: dict[str, Row] = {}
    for i, name in enumerate(CUSTOMERS, 1):
        customers[f"cus_{i}"] = {"name": name, "email": customer_email(name)}
        for status in ("open", "open", "paid"):
            invoices[f"inv_{len(invoices) + 1}"] = {
                "customer": f"cus_{i}",
                "amount_cents": rng.randint(20, 500) * 100,
                "status": status,
                "memo": "",
            }
        for day in rng.sample(range(1, 29), 2):
            payments[f"pay_{len(payments) + 1}"] = {
                "customer": f"cus_{i}",
                "amount_cents": rng.randint(20, 500) * 100,
                "refunded_cents": 0,
                "date": f"2026-12-{day:02}",
            }
    return {"customers": customers, "invoices": invoices, "payments": payments}


def make_world(rng: random.Random) -> World:
    return World(
        fixture={
            "repos": _repos(rng),
            "messaging": _messaging(rng),
            "files": _files(rng),
            "database": _database(rng),
            "calendar": _calendar(rng),
            "email": _email(rng),
            "payments": _payments(rng),
        }
    )
