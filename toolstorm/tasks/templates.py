"""Task templates. Each one draws parameters from a seeded world and returns the
prompt, the gold sequence and a checker written against the final state.

Prompts always name the provider and every value the checker looks at, so a task has
one right outcome.
"""

from __future__ import annotations

import random
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from toolstorm.tasks.fixtures import (
    CHANNELS,
    CUSTOMERS,
    FLAGS,
    LABELS,
    PEOPLE,
    PLANS,
    REPOS,
    SERVICES,
)
from toolstorm.tasks.spec import Checker, GoldCall, Outcome, TaskTier
from toolstorm.tools.toolbox import SUBMIT_ANSWER
from toolstorm.world import Row, World


@dataclass(frozen=True)
class Draft:
    prompt: str
    gold: list[GoldCall]
    check: Checker


Template = Callable[[random.Random, World], Draft]


@dataclass(frozen=True)
class TemplateInfo:
    name: str
    tier: TaskTier
    count: int
    build: Template


TEMPLATES: list[TemplateInfo] = []
HARD_TEMPLATES: list[TemplateInfo] = []
"""Filled by ``hard.py``."""
HARD_DEV_TEMPLATES: list[TemplateInfo] = []
"""Filled by ``hard_dev.py``. For choosing router settings, never for reporting."""
HARD_DEV2_TEMPLATES: list[TemplateInfo] = []
"""The same, filled by ``hard_dev2.py``."""


def template(
    tier: TaskTier, count: int, into: list[TemplateInfo] = TEMPLATES
) -> Callable[[Template], Template]:
    def register(fn: Template) -> Template:
        name = getattr(fn, "__name__", "").replace("_", "-")
        into.append(TemplateInfo(name, tier, count, fn))
        return fn

    return register


def call(tool: str, /, **args: Any) -> GoldCall:
    return GoldCall(tool, args)


def submit(*items: object) -> GoldCall:
    return GoldCall(SUBMIT_ANSWER, {"answer": [str(i) for i in items]})


def has(*parts: object) -> Callable[[str], bool]:
    """Text contains every part, ignoring case and thousands separators. A part that
    starts or ends in a digit must not run into another digit, so 4 doesn't match 14."""

    def found(part: str, text: str) -> bool:
        left = r"(?<!\d)" if part[:1].isdigit() else ""
        right = r"(?!\d)" if part[-1:].isdigit() else ""
        return re.search(left + re.escape(part) + right, text) is not None

    return lambda text: all(found(str(p).lower(), text.lower().replace(",", "")) for p in parts)


def one_more(old: list[Any]) -> Callable[[list[Any]], bool]:
    size = len(old)
    return lambda new: len(new) == size + 1


def dollars(cents: int) -> str:
    return f"{cents / 100:.2f}"


def _issues(w: World, repo: str, state: str = "open") -> list[Row]:
    rows = w.fixture["repos"]["issues"].values()
    return [i for i in rows if i["repo"] == repo and i["state"] == state]


def _expect_message(o: Outcome, to: str, *parts: object) -> None:
    [message] = o.created("slack/messages")
    o.expect(message["to"] == to, f"message went to {message['to']}, not {to}")
    o.expect(has(*parts)(message["text"]), f"message text lacks {parts}")


def _expect_email(row: Row, to: str, *parts: object) -> bool:
    """Sent to the right address, with every part somewhere in the subject or the body."""
    text = f"{row['subject']}\n{row['body']}"
    return bool(row["folder"] == "sent" and row["to"] == to and has(*parts)(text))


# --- Single call -----------------------------------------------------------------


@template(TaskTier.SINGLE, 5)
def find_labeled_issues(rng: random.Random, w: World) -> Draft:
    repo = rng.choice(REPOS)
    label = rng.choice(sorted({x for i in _issues(w, repo) for x in i["labels"]}))
    numbers = [i["number"] for i in _issues(w, repo) if label in i["labels"]]
    return Draft(
        f"Which open issues in the GitHub repo {repo} have the label {label}? "
        "Submit the issue numbers as the answer.",
        [call("github_search_issues", repo=repo, state="open", label=label), submit(*numbers)],
        lambda o: o.answer(*numbers),
    )


@template(TaskTier.SINGLE, 5)
def file_issue(rng: random.Random, w: World) -> Draft:
    repo, label, service = rng.choice(REPOS), rng.choice(LABELS), rng.choice(SERVICES)
    title = f"Upgrade the {service} client"

    def check(o: Outcome) -> None:
        [issue] = o.created("github/issues")
        o.expect(issue["repo"] == repo, "issue is in the wrong repo")
        o.expect(issue["title"] == title, "wrong title")
        o.expect(issue["labels"] == [label], "wrong labels")

    return Draft(
        f'Open a GitHub issue in {repo} titled "{title}" with the label {label}.',
        [call("github_create_issue", repo=repo, title=title, labels=[label])],
        check,
    )


@template(TaskTier.SINGLE, 5)
def close_one_issue(rng: random.Random, w: World) -> Draft:
    repo = rng.choice(REPOS)
    number = rng.choice(_issues(w, repo))["number"]
    return Draft(
        f"Close issue #{number} in the GitHub repo {repo}.",
        [call("github_close_issue", repo=repo, number=number)],
        lambda o: o.changed("github/issues", f"{repo}#{number}", state="closed"),
    )


@template(TaskTier.SINGLE, 5)
def assign_one_issue(rng: random.Random, w: World) -> Draft:
    repo = rng.choice(REPOS)
    issue = rng.choice(_issues(w, repo))
    person = rng.choice([p for p in PEOPLE if p != issue["assignee"]])
    number = issue["number"]
    return Draft(
        f"Assign GitHub issue #{number} in {repo} to {person}.",
        [call("github_assign_issue", repo=repo, number=number, assignee=person)],
        lambda o: o.changed("github/issues", f"{repo}#{number}", assignee=person),
    )


@template(TaskTier.SINGLE, 5)
def label_one_issue(rng: random.Random, w: World) -> Draft:
    repo = rng.choice(REPOS)
    issue = rng.choice(_issues(w, repo))
    label = rng.choice([x for x in LABELS if x not in issue["labels"]])
    number, labels = issue["number"], sorted([*issue["labels"], label])
    return Draft(
        f"Add the label {label} to GitHub issue #{number} in {repo}. Keep its other labels.",
        [call("github_add_label", repo=repo, number=number, label=label)],
        lambda o: o.changed("github/issues", f"{repo}#{number}", labels=labels),
    )


@template(TaskTier.SINGLE, 5)
def post_to_channel(rng: random.Random, w: World) -> Draft:
    channel, service = rng.choice(CHANNELS), rng.choice(SERVICES)
    text = f"Maintenance on {service} starts at {rng.randint(18, 22)}:00"
    return Draft(
        f'Post this message in the Slack channel #{channel}: "{text}"',
        [call("slack_post_message", channel=channel, text=text)],
        lambda o: _expect_message(o, f"#{channel}", text),
    )


@template(TaskTier.SINGLE, 5)
def message_person(rng: random.Random, w: World) -> Draft:
    person, service = rng.choice(PEOPLE), rng.choice(SERVICES)
    text = f"Please review the {service} runbook"
    return Draft(
        f'Send {person} a private Slack message saying "{text}".',
        [call("slack_send_direct_message", user=person, text=text)],
        lambda o: _expect_message(o, f"@{person}", text),
    )


@template(TaskTier.SINGLE, 5)
def react_to_message(rng: random.Random, w: World) -> Draft:
    key = rng.choice(sorted(w.fixture["messaging"]["messages"]))
    emoji = rng.choice(["eyes", "tada", "thumbsup", "rocket"])
    return Draft(
        f"Add a :{emoji}: reaction to the Slack message {key}.",
        [call("slack_add_reaction", message_id=key, emoji=emoji)],
        lambda o: o.changed("slack/messages", key, reactions=[emoji]),
    )


@template(TaskTier.SINGLE, 5)
def delete_one_file(rng: random.Random, w: World) -> Draft:
    path = rng.choice(sorted(w.fixture["files"]["files"]))
    return Draft(
        f"Delete the file {path} from the filesystem.",
        [call("filesystem_delete_file", path=path)],
        lambda o: o.deleted("filesystem/files", path),
    )


@template(TaskTier.SINGLE, 5)
def move_one_file(rng: random.Random, w: World) -> Draft:
    files = w.fixture["files"]["files"]
    path = rng.choice([p for p in sorted(files) if p.startswith("/notes/")])
    target = f"/archive/{rng.choice([2024, 2025, 2026])}/{path.rsplit('/', 1)[1]}"
    row = files[path]

    def check(o: Outcome) -> None:
        o.deleted("filesystem/files", path)
        o.expect(o.created_at("filesystem/files", target) == row, "content changed in the move")

    return Draft(
        f"Move the file {path} to {target} on the filesystem.",
        [call("filesystem_move_file", source=path, destination=target)],
        check,
    )


@template(TaskTier.SINGLE, 5)
def count_orders(rng: random.Random, w: World) -> Draft:
    status, customer = rng.choice(["pending", "shipped", "returned"]), rng.randint(1, 6)
    where = {"status": status, "customer_id": customer}
    rows = [r for k, r in w.fixture["database"]["rows"].items() if k.startswith("orders/")]
    count = sum(r["status"] == status and r["customer_id"] == customer for r in rows)
    return Draft(
        f"In the Postgres table orders, how many rows have status {status} and "
        f"customer_id {customer}? Submit the number as the answer.",
        [call("postgres_query_rows", table="orders", where=where), submit(count)],
        lambda o: o.answer(count),
    )


@template(TaskTier.SINGLE, 5)
def change_plan(rng: random.Random, w: World) -> Draft:
    key = rng.randint(1, len(CUSTOMERS))
    old = w.fixture["database"]["rows"][f"customers/{key}"]["plan"]
    plan = rng.choice([p for p in PLANS if p != old])
    return Draft(
        f"In the Postgres table customers, set plan to {plan} for the row with id {key}.",
        [call("postgres_update_rows", table="customers", where={"id": key}, values={"plan": plan})],
        lambda o: o.changed("postgres/rows", f"customers/{key}", plan=plan),
    )


@template(TaskTier.SINGLE, 5)
def move_meeting(rng: random.Random, w: World) -> Draft:
    key = rng.choice(sorted(w.fixture["calendar"]["events"]))
    date, start = f"2027-01-{rng.randint(11, 15)}", f"{rng.randint(17, 19)}:00"
    return Draft(
        f"Move the Google Calendar event {key} to {date} at {start}.",
        [call("google_calendar_reschedule_event", event_id=key, date=date, start=start)],
        lambda o: o.changed("google_calendar/events", key, date=date, start=start),
    )


@template(TaskTier.SINGLE, 5)
def send_one_email(rng: random.Random, w: World) -> Draft:
    to = f"{rng.choice(PEOPLE)}@acme.test"
    topic = rng.choice(["badge", "parking spot", "laptop", "visitor pass"])
    body = f"Your {topic} is ready for pickup"

    def check(o: Outcome) -> None:
        [mail] = o.created("gmail/emails")
        o.expect(_expect_email(mail, to), "wrong recipient or folder")
        o.expect(mail["subject"].strip().lower() == "pickup", "wrong subject")
        o.expect(has(body)(mail["body"]), "wrong body")

    return Draft(
        f'Send an email from Gmail to {to} with the subject "Pickup" and the body "{body}".',
        [call("gmail_send_email", to=to, subject="Pickup", body=body)],
        check,
    )


@template(TaskTier.SINGLE, 5)
def partial_refund(rng: random.Random, w: World) -> Draft:
    key = rng.choice(sorted(w.fixture["payments"]["payments"]))
    cents = rng.randint(5, 19) * 100
    return Draft(
        f"Refund ${dollars(cents)} of the Stripe payment {key}.",
        [call("stripe_refund_payment", payment_id=key, amount_cents=cents)],
        lambda o: o.changed("stripe/payments", key, refunded_cents=cents),
    )


@template(TaskTier.SINGLE, 5)
def draft_invoice(rng: random.Random, w: World) -> Draft:
    customer, cents = f"cus_{rng.randint(1, 6)}", rng.randint(50, 400) * 100

    def check(o: Outcome) -> None:
        [invoice] = o.created("stripe/invoices")
        o.expect(invoice["customer"] == customer, "wrong customer")
        o.expect(invoice["amount_cents"] == cents, "wrong amount")

    return Draft(
        f"Create a Stripe invoice of ${dollars(cents)} for the customer {customer}. "
        "Don't charge them.",
        [call("stripe_create_invoice", customer_id=customer, amount_cents=cents)],
        check,
    )


# --- Chains of 3 to 8 calls --------------------------------------------------------


@template(TaskTier.CHAIN, 7)
def bump_version_pr(rng: random.Random, w: World) -> Draft:
    repo = rng.choice(REPOS)
    version = f"{rng.randint(5, 9)}.{rng.randint(0, 9)}.0"
    branch = f"release-{version}"
    main = w.fixture["repos"]["branches"][f"{repo}@main"]

    def check(o: Outcome) -> None:
        row = o.created_at("github/branches", f"{repo}@{branch}")
        o.expect(row["files"].pop("VERSION", "").strip() == version, "VERSION is wrong")
        o.expect(
            row["files"] == {k: v for k, v in main["files"].items() if k != "VERSION"},
            "other files changed",
        )
        o.expect(len(row["commits"]) == len(main["commits"]) + 1, "expected one commit")
        [pull] = o.created("github/pulls")
        o.expect((pull["repo"], pull["head"], pull["base"]) == (repo, branch, "main"), "wrong PR")
        _expect_message(o, "#eng", f"https://git.test/{repo}/pull/{pull['number']}")

    return Draft(
        f"In the GitHub repo {repo}, create a branch named {branch} from main, set the content "
        f"of the VERSION file to {version} in a single commit, and open a pull request into "
        "main. Then post the pull request URL in the Slack channel #eng.",
        [
            call("github_create_branch", repo=repo, branch=branch),
            call("github_commit_file", repo=repo, branch=branch, path="VERSION",
                 content=f"{version}\n", message=f"Release {version}"),
            call("github_open_pull_request", repo=repo, head=branch, title=f"Release {version}"),
            call("slack_post_message", channel="eng", text="Release PR: ${2.url}"),
        ],
        check,
    )  # fmt: skip


@template(TaskTier.CHAIN, 7)
def outage_to_issue(rng: random.Random, w: World) -> Draft:
    repo, service = rng.choice(REPOS), rng.choice(SERVICES)
    code = f"E{rng.randint(1000, 9999)}"
    label = rng.choice(["bug", "perf", "security"])
    messages = w.fixture["messaging"]["messages"]
    messages[f"msg_{len(messages) + 1}"] = {
        "to": "#incidents",
        "from": rng.choice(PEOPLE),
        "text": f"{service} is down, error code {code}",
        "reactions": [],
    }

    def check(o: Outcome) -> None:
        [issue] = o.created("github/issues")
        o.expect(issue["repo"] == repo and has(service, code)(issue["title"]), "wrong issue")
        o.expect(issue["labels"] == [label], "wrong labels")
        _expect_message(o, "#incidents", f"https://git.test/{repo}/issues/{issue['number']}")

    return Draft(
        "Someone reported an outage in the Slack channel #incidents. Open a GitHub issue in "
        f"{repo} with the label {label} whose title has the service name and the error code. "
        "Then post the issue URL in #incidents.",
        [
            call("slack_read_channel", channel="incidents"),
            call(
                "github_create_issue", repo=repo, title=f"{service} outage: {code}", labels=[label]
            ),
            call("slack_post_message", channel="incidents", text="Tracking: ${1.url}"),
        ],
        check,
    )


@template(TaskTier.CHAIN, 7)
def assign_unowned_issues(rng: random.Random, w: World) -> Draft:
    repo, person = rng.choice(REPOS), rng.choice(PEOPLE)
    opened = _issues(w, repo)
    unowned = rng.sample(opened, rng.randint(2, 4))
    for issue in opened:
        issue["assignee"] = None if issue in unowned else rng.choice(PEOPLE)
    numbers = sorted(i["number"] for i in unowned)

    def check(o: Outcome) -> None:
        for number in numbers:
            o.changed("github/issues", f"{repo}#{number}", assignee=person)

    return Draft(
        f"Find every open issue in the GitHub repo {repo} that has no assignee, and assign "
        f"all of them to {person}. Leave the other issues alone.",
        [
            call("github_search_issues", repo=repo, state="open"),
            *(call("github_assign_issue", repo=repo, number=n, assignee=person) for n in numbers),
        ],
        check,
    )


def _customer(rng: random.Random, w: World) -> tuple[str, str]:
    key = rng.choice(sorted(w.fixture["payments"]["customers"]))
    return key, w.fixture["payments"]["customers"][key]["email"]


@template(TaskTier.CHAIN, 6)
def invoice_reminder(rng: random.Random, w: World) -> Draft:
    key, email = _customer(rng, w)
    invoices = w.fixture["payments"]["invoices"].values()
    total = sum(
        i["amount_cents"] for i in invoices if i["customer"] == key and i["status"] == "open"
    )
    return Draft(
        f"Find the Stripe customer with the email {email}, add up their open invoices, and "
        "send them an email from Gmail that states the total they owe in dollars, "
        "like 1234.00.",
        [
            call("stripe_get_customer", email=email),
            call("stripe_list_invoices", customer_id="${0.id}", status="open"),
            call("gmail_send_email", to=email, subject="Open balance",
                 body=f"Your open balance is ${dollars(total)}."),
        ],
        lambda o: o.expect(
            _expect_email(o.created("gmail/emails")[0], email, dollars(total)), "wrong email"
        ),
    )  # fmt: skip


@template(TaskTier.CHAIN, 6)
def refund_latest_payment(rng: random.Random, w: World) -> Draft:
    key, email = _customer(rng, w)
    mine = [(k, p) for k, p in w.fixture["payments"]["payments"].items() if p["customer"] == key]
    latest, row = max(mine, key=lambda item: item[1]["date"])
    cents = row["amount_cents"]

    def check(o: Outcome) -> None:
        o.changed("stripe/payments", latest, refunded_cents=cents)
        [mail] = o.created("gmail/emails")
        o.expect(_expect_email(mail, email, latest), "wrong email")

    return Draft(
        f"Fully refund the most recent Stripe payment of the customer with the email {email}. "
        "Then send them an email from Gmail that mentions the payment ID.",
        [
            call("stripe_get_customer", email=email),
            call("stripe_list_payments", customer_id="${0.id}"),
            call("stripe_refund_payment", payment_id=latest, amount_cents=cents),
            call("gmail_send_email", to=email, subject="Refund", body=f"We refunded {latest}."),
        ],
        check,
    )


@template(TaskTier.CHAIN, 7)
def email_to_event(rng: random.Random, w: World) -> Draft:
    sender, guest = rng.sample(PEOPLE, 2)
    date, start = f"2027-01-{rng.randint(11, 29)}", f"{rng.randint(10, 16)}:00"
    emails = w.fixture["email"]["emails"]
    key = f"em_{len(emails) + 1}"
    emails[key] = {
        "folder": "inbox",
        "from": f"{sender}@acme.test",
        "to": "agent@acme.test",
        "subject": "Kickoff request",
        "body": f"Please book the kickoff on {date} at {start} with {guest} and me.",
    }

    def check(o: Outcome) -> None:
        [event] = o.created("google_calendar/events")
        o.expect(event["title"] == "Kickoff", "wrong title")
        o.expect((event["date"], event["start"]) == (date, start), "wrong time")
        o.expect(event["attendees"] == sorted([sender, guest]), "wrong attendees")

    return Draft(
        'There is an email in Gmail with the subject "Kickoff request". Create the event it '
        'asks for in Google Calendar, titled "Kickoff", and invite both people by username '
        f"(the sender's username is {sender}).",
        [
            call("gmail_search_emails", text="Kickoff request"),
            call("gmail_read_email", email_id=key),
            call("google_calendar_create_event", title="Kickoff", date=date, start=start,
                 attendees=[sender, guest]),
        ],
        check,
    )  # fmt: skip


@template(TaskTier.CHAIN, 7)
def merge_and_close(rng: random.Random, w: World) -> Draft:
    repo = rng.choice(REPOS)
    pull = next(p for p in w.fixture["repos"]["pulls"].values() if p["repo"] == repo)
    issue, channel = rng.choice(_issues(w, repo))["number"], rng.choice(CHANNELS)
    number = pull["number"]

    def check(o: Outcome) -> None:
        o.changed("github/pulls", f"{repo}!{number}", state="merged")
        o.changed(
            "github/branches",
            f"{repo}@main",
            files=lambda files: "src/fix.py" in files,
            commits=one_more(["Initial commit"]),
        )
        o.changed("github/issues", f"{repo}#{issue}", state="closed")
        _expect_message(o, f"#{channel}", number, issue)

    return Draft(
        f"The GitHub repo {repo} has one open pull request. Merge it, close issue #{issue} in "
        f"the same repo, and post a message in the Slack channel #{channel} that gives both "
        "the pull request number and the issue number.",
        [
            call("github_list_pull_requests", repo=repo, state="open"),
            call("github_merge_pull_request", repo=repo, number=number),
            call("github_close_issue", repo=repo, number=issue),
            call("slack_post_message", channel=channel, text=f"Merged #{number}, closed #{issue}"),
        ],
        check,
    )


@template(TaskTier.CHAIN, 7)
def enable_flag(rng: random.Random, w: World) -> Draft:
    flag, person = rng.choice(FLAGS), rng.choice(PEOPLE)
    rows = w.fixture["database"]["rows"]
    key = next(k for k, r in rows.items() if k.startswith("feature_flags/") and r["name"] == flag)
    flag_id = rows[key]["id"]

    def check(o: Outcome) -> None:
        o.changed("postgres/rows", key, enabled=True)
        _expect_message(o, f"@{person}", flag, flag_id)

    return Draft(
        f"Turn on the feature flag {flag} in the Postgres table feature_flags. Then send "
        f"{person} a private Slack message with the flag's name and its row id.",
        [
            call("postgres_query_rows", table="feature_flags", where={"name": flag}),
            call("postgres_update_rows", table="feature_flags", where={"name": flag},
                 values={"enabled": True}),
            call("slack_send_direct_message", user=person, text=f"{flag} (id {flag_id}) is on"),
        ],
        check,
    )  # fmt: skip


@template(TaskTier.CHAIN, 7)
def order_report(rng: random.Random, w: World) -> Draft:
    status, person = rng.choice(["pending", "shipped", "returned"]), rng.choice(PEOPLE)
    path = f"/reports/{status}-orders.txt"
    rows = [r for k, r in w.fixture["database"]["rows"].items() if k.startswith("orders/")]
    count = sum(r["status"] == status for r in rows)
    to = f"{person}@acme.test"

    def check(o: Outcome) -> None:
        text = o.created_at("filesystem/files", path)["content"].strip()
        o.expect(text == str(count), f"report says {text!r}")
        [mail] = o.created("gmail/emails")
        o.expect(_expect_email(mail, to, path), "wrong email")

    return Draft(
        f"Count the rows with status {status} in the Postgres table orders. Write only that "
        f"number to {path} on the filesystem, then email {to} from Gmail with the file's path.",
        [
            call("postgres_query_rows", table="orders", where={"status": status}),
            call("filesystem_write_file", path=path, content=str(count)),
            call(
                "gmail_send_email", to=to, subject="Order report", body=f"The report is at {path}"
            ),
        ],
        check,
    )


@template(TaskTier.CHAIN, 7)
def config_ticket(rng: random.Random, w: World) -> Draft:
    service, repo, person = rng.choice(SERVICES), rng.choice(REPOS), rng.choice(PEOPLE)
    path = f"/services/{service}/config.yaml"
    timeout = w.fixture["files"]["files"][path]["content"].split("timeout: ")[1].split("\n")[0]
    title = f"Review {service} timeout of {timeout}"

    def check(o: Outcome) -> None:
        [issue] = o.created("github/issues")
        o.expect(issue["repo"] == repo and issue["title"] == title, "wrong issue")
        o.expect(issue["assignee"] == person, "wrong assignee")

    return Draft(
        f"Read the timeout value in {path} on the filesystem. Open a GitHub issue in {repo} "
        f'titled "Review {service} timeout of N", where N is that value, and assign it to '
        f"{person}.",
        [
            call("filesystem_read_file", path=path),
            call("github_create_issue", repo=repo, title=title),
            call("github_assign_issue", repo=repo, number="${1.number}", assignee=person),
        ],
        check,
    )


@template(TaskTier.CHAIN, 8)
def cancel_and_notify(rng: random.Random, w: World) -> Draft:
    events = w.fixture["calendar"]["events"]
    key = rng.choice(sorted(events))
    title, people = events[key]["title"], events[key]["attendees"]

    def check(o: Outcome) -> None:
        o.changed("google_calendar/events", key, status="cancelled")
        messages = o.created("slack/messages", len(people))
        o.expect(sorted(m["to"] for m in messages) == [f"@{p}" for p in people], "wrong people")
        o.expect(all(has(title)(m["text"]) for m in messages), "message lacks the event title")

    return Draft(
        f'Cancel the Google Calendar event "{title}" and send each attendee one private Slack '
        "message that names the event.",
        [
            call("google_calendar_list_events"),
            call("google_calendar_cancel_event", event_id=key),
            *(
                call("slack_send_direct_message", user=p, text=f"{title} is cancelled")
                for p in people
            ),
        ],
        check,
    )


@template(TaskTier.CHAIN, 8)
def bill_customer(rng: random.Random, w: World) -> Draft:
    key, email = _customer(rng, w)
    cents = rng.randint(50, 400) * 100
    invoice_id = f"inv_{len(w.fixture['payments']['invoices']) + 1}"

    def check(o: Outcome) -> None:
        invoice = o.created_at("stripe/invoices", invoice_id)
        o.expect((invoice["customer"], invoice["amount_cents"]) == (key, cents), "wrong invoice")
        [mail] = o.created("gmail/emails")
        o.expect(_expect_email(mail, email, invoice_id), "wrong email")

    return Draft(
        f"Create a Stripe invoice of ${dollars(cents)} for the customer with the email {email}. "
        "Then email them from Gmail with the invoice ID.",
        [
            call("stripe_get_customer", email=email),
            call("stripe_create_invoice", customer_id="${0.id}", amount_cents=cents),
            call("gmail_send_email", to=email, subject="New invoice",
                 body="Your invoice is ${1.invoice_id}"),
        ],
        check,
    )  # fmt: skip


# --- Long horizon: 20+ calls ---------------------------------------------------------


@template(TaskTier.LONG, 9)
def migrate_service_configs(rng: random.Random, w: World) -> Draft:
    files = w.fixture["files"]["files"]
    options = {
        "region": ("eu-west-1", "us-east-1", "ap-south-1"),
        "tracing": ("on", "off", "sampled"),
        "tls": ("strict", "optional"),
        "cache": ("redis", "local", "none"),
        "pool_size": ("10", "20", "40"),
    }
    key = rng.choice(sorted(options))
    value = rng.choice(options[key])
    paths = [f"/services/{s}/config.yaml" for s in SERVICES]
    wanted = {p: f"{files[p]['content']}{key}: {value}\n" for p in paths}

    def check(o: Outcome) -> None:
        for path, text in wanted.items():
            o.changed("filesystem/files", path, content=lambda c, t=text: c.rstrip() == t.rstrip())

    return Draft(
        f"On the filesystem, every service has a file /services/<name>/config.yaml. Add the line "
        f'"{key}: {value}" at the end of each one and keep the other lines as they are. '
        "Read each file again afterwards to verify it.",
        [
            call("filesystem_list_directory", path="/services"),
            *(call("filesystem_read_file", path=p) for p in paths),
            *(call("filesystem_write_file", path=p, content=t) for p, t in wanted.items()),
            *(call("filesystem_read_file", path=p) for p in paths),
        ],
        check,
    )


@template(TaskTier.LONG, 9)
def triage_all_issues(rng: random.Random, w: World) -> Draft:
    label, quarter = rng.choice(["triaged", "reviewed", "backlog"]), rng.choice(["Q1", "Q2", "Q3"])
    comment = f"Triaged for 2027-{quarter}"
    issues = [i for repo in REPOS for i in _issues(w, repo)]

    def check(o: Outcome) -> None:
        for i in issues:
            o.changed(
                "github/issues",
                f"{i['repo']}#{i['number']}",
                labels=sorted([*i["labels"], label]),
                comments=lambda c: len(c) == 1 and has(comment)(c[0]),
            )

    gold = [call("github_search_issues", repo=r, state="open") for r in REPOS]
    for i in issues:
        gold.append(call("github_add_label", repo=i["repo"], number=i["number"], label=label))
        gold.append(
            call("github_comment_on_issue", repo=i["repo"], number=i["number"], body=comment)
        )
    return Draft(
        f"For every open issue in the GitHub repos {', '.join(REPOS)}: add the label {label} and "
        f'post one comment that says "{comment}". Don\'t touch closed issues.',
        gold,
        check,
    )


@template(TaskTier.LONG, 9)
def dunning_run(rng: random.Random, w: World) -> Draft:
    pay = w.fixture["payments"]
    plan = rng.choice(["past_due", "on_hold", "needs_review"])
    contact = f"{rng.choice(PEOPLE)}@acme.test"
    totals = {
        c["email"]: sum(
            i["amount_cents"]
            for i in pay["invoices"].values()
            if i["customer"] == key and i["status"] == "open"
        )
        for key, c in pay["customers"].items()
    }
    gold = [call("postgres_query_rows", table="customers", where={})]
    for email, total in totals.items():
        base = len(gold)
        gold += [
            call("stripe_get_customer", email=email),
            call("stripe_list_invoices", customer_id=f"${{{base}.id}}", status="open"),
            call("gmail_send_email", to=email, subject="Open balance",
                 body=f"You owe ${dollars(total)}. Questions? Write to {contact}."),
            call("postgres_update_rows", table="customers", where={"email": email},
                 values={"plan": plan}),
        ]  # fmt: skip

    def check(o: Outcome) -> None:
        for i in range(1, len(CUSTOMERS) + 1):
            o.changed("postgres/rows", f"customers/{i}", plan=plan)
        mails = {m["to"]: m for m in o.created("gmail/emails", len(totals))}
        for email, total in totals.items():
            o.expect(
                email in mails and _expect_email(mails[email], email, dollars(total), contact),
                f"missing or wrong email for {email}",
            )

    return Draft(
        "For every customer in the Postgres table customers: look them up in Stripe by email, add "
        "up their open invoices, and send them one email from Gmail with the total in dollars "
        f"(like 1234.00) and the contact address {contact}. Then set their plan to {plan} in the "
        "Postgres table.",
        gold,
        check,
    )


@template(TaskTier.LONG, 9)
def release_train(rng: random.Random, w: World) -> Draft:
    version = f"{rng.randint(5, 9)}.{rng.randint(0, 9)}.{rng.randint(0, 9)}"
    branch, person = f"release-{version}", rng.choice(PEOPLE)
    changelog = f"Release {version}"
    gold: list[GoldCall] = []
    for repo in REPOS:
        base = len(gold)
        gold += [
            call("github_create_branch", repo=repo, branch=branch),
            call("github_commit_file", repo=repo, branch=branch, path="VERSION",
                 content=f"{version}\n", message="Bump version"),
            call("github_commit_file", repo=repo, branch=branch, path="CHANGELOG.md",
                 content=f"{changelog}\n", message="Add changelog"),
            call("github_open_pull_request", repo=repo, head=branch, title=f"Release {version}"),
            call("slack_post_message", channel="releases", text=f"${{{base + 3}.url}}"),
        ]  # fmt: skip
    gold.append(call("slack_send_direct_message", user=person, text=f"{version} is ready"))

    def check(o: Outcome) -> None:
        for repo in REPOS:
            row = o.created_at("github/branches", f"{repo}@{branch}")
            files = dict(w.fixture["repos"]["branches"][f"{repo}@main"]["files"])
            files.update({"VERSION": version, "CHANGELOG.md": changelog})
            got = {k: v.strip() for k, v in row["files"].items()}
            o.expect(got == {k: v.strip() for k, v in files.items()}, f"wrong files in {repo}")
            o.expect(len(row["commits"]) == 3, f"expected two commits in {repo}")
        pulls = o.created("github/pulls", len(REPOS))
        o.expect({p["repo"] for p in pulls} == set(REPOS), "a repo has no pull request")
        o.expect(all((p["head"], p["base"]) == (branch, "main") for p in pulls), "wrong branches")
        messages = o.created("slack/messages", len(REPOS) + 1)
        for p in pulls:
            url = f"https://git.test/{p['repo']}/pull/{p['number']}"
            posts = [m for m in messages if m["to"] == "#releases" and has(url)(m["text"])]
            o.expect(len(posts) == 1, f"expected one post for {url}")
        direct = [m for m in messages if m["to"] == f"@{person}" and has(version)(m["text"])]
        o.expect(len(direct) == 1, "missing private message")

    return Draft(
        f"Prepare release {version} in each of the GitHub repos {', '.join(REPOS)}: create the "
        f"branch {branch} from main, commit VERSION with the content {version}, commit "
        f'CHANGELOG.md with the content "{changelog}" (one commit per file), and open a pull '
        "request into main. Post each pull request URL as its own message in the Slack channel "
        f"#releases. At the end, send {person} a private Slack message that mentions {version}.",
        gold,
        check,
    )
