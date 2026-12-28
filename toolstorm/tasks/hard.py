"""The hard suite: longer jobs where the agent has to find the rules and the data first.

Each template needs lookups across services, a condition that decides what happens to each
item, and items that must be left alone. As in the core suite, prompts name the provider
and every value the checker looks at, so each task has one right outcome, and the 50 real
tools are enough to reach it.
"""

from __future__ import annotations

import random
from collections.abc import Callable

from toolstorm.tasks.fixtures import CUSTOMERS, FLAGS, PEOPLE, REPOS, SERVICES, customer_email
from toolstorm.tasks.spec import GoldCall, Outcome, TaskTier
from toolstorm.tasks.templates import (
    HARD_TEMPLATES,
    Draft,
    Template,
    _expect_email,
    _expect_message,
    _issues,
    call,
    dollars,
    has,
    one_more,
    submit,
    template,
)
from toolstorm.world import Row, World


def hard(count: int) -> Callable[[Template], Template]:
    def register(fn: Template) -> Template:
        return template(TaskTier.HARD, count, HARD_TEMPLATES)(fn)

    return register


def _add_file(w: World, path: str, text: str) -> None:
    w.fixture["files"]["files"][path] = {"content": text}


def _add_email(w: World, sender: str, subject: str, body: str) -> str:
    emails = w.fixture["email"]["emails"]
    key = f"em_{len(emails) + 1}"
    emails[key] = {
        "folder": "inbox",
        "from": sender,
        "to": "agent@acme.test",
        "subject": subject,
        "body": body,
    }
    return key


def _add_message(w: World, channel: str, sender: str, text: str) -> None:
    messages = w.fixture["messaging"]["messages"]
    key = f"msg_{len(messages) + 1}"
    messages[key] = {"to": f"#{channel}", "from": sender, "text": text, "reactions": []}


def _rows(w: World, table: str) -> list[Row]:
    rows = w.fixture["database"]["rows"]
    return [r for k, r in rows.items() if k.startswith(f"{table}/")]


def _more_orders(rng: random.Random, w: World, total: int = 40) -> None:
    rows = w.fixture["database"]["rows"]
    for i in range(len(_rows(w, "orders")) + 1, total + 1):
        rows[f"orders/{i}"] = {
            "id": i,
            "customer_id": rng.randint(1, len(CUSTOMERS)),
            "status": rng.choice(["pending", "shipped", "returned"]),
            "total_cents": rng.randint(10, 900) * 100,
        }


def _shuffle_stripe_ids(rng: random.Random, w: World) -> None:
    """Break the accident that Stripe customer N is row N of the customers table."""
    customers = w.fixture["payments"]["customers"]
    names = rng.sample(CUSTOMERS, len(CUSTOMERS))
    for key, name in zip(sorted(customers), names, strict=True):
        customers[key] = {"name": name, "email": customer_email(name)}


def _open_total(w: World, customer: str) -> int:
    invoices = w.fixture["payments"]["invoices"].values()
    return sum(
        i["amount_cents"] for i in invoices if i["customer"] == customer and i["status"] == "open"
    )


@hard(5)
def next_minor_release(rng: random.Random, w: World) -> Draft:
    repo, channel = rng.choice(REPOS), rng.choice(["eng", "releases"])
    main = w.fixture["repos"]["branches"][f"{repo}@main"]
    major, minor, _ = main["files"]["VERSION"].strip().split(".")
    version = f"{major}.{int(minor) + 1}.0"
    branch, changelog = f"release-{version}", f"Release {version}"

    def check(o: Outcome) -> None:
        row = o.created_at("github/branches", f"{repo}@{branch}")
        got = {k: v.strip() for k, v in row["files"].items()}
        want = {k: v.strip() for k, v in main["files"].items()}
        want |= {"VERSION": version, "CHANGELOG.md": changelog}
        o.expect(got == want, "wrong files on the branch")
        o.expect(len(row["commits"]) == len(main["commits"]) + 2, "expected two commits")
        [pull] = o.created("github/pulls")
        o.expect((pull["repo"], pull["head"], pull["base"]) == (repo, branch, "main"), "wrong PR")
        o.expect(pull["state"] == "open", f"pull request is {pull['state']}")
        _expect_message(o, f"#{channel}", f"https://git.test/{repo}/pull/{pull['number']}")

    return Draft(
        f"Prepare the next minor release of the GitHub repo {repo}. Take the version in the "
        "VERSION file on main, raise the middle number by one and set the last number to 0. "
        "Create a branch named release-<new version> from main. On it, set VERSION to the new "
        'version and add a CHANGELOG.md that says "Release <new version>", one commit per file. '
        "Then open a pull request into main that is ready for review, and post its URL in the "
        f"Slack channel #{channel}.",
        [
            call("github_read_repo_file", repo=repo, path="VERSION"),
            call("github_create_branch", repo=repo, branch=branch),
            call("github_commit_file", repo=repo, branch=branch, path="VERSION",
                 content=f"{version}\n", message="Bump version"),
            call("github_commit_file", repo=repo, branch=branch, path="CHANGELOG.md",
                 content=f"{changelog}\n", message="Add changelog"),
            call("github_open_pull_request", repo=repo, head=branch, title=changelog),
            call("slack_post_message", channel=channel, text="Ready for review: ${4.url}"),
        ],
        check,
    )  # fmt: skip


@hard(5)
def refund_requests(rng: random.Random, w: World) -> Draft:
    pay = w.fixture["payments"]
    cutoff = rng.randint(10, 18)
    _add_file(
        w,
        "/handbook/refunds.md",
        f"# Refunds\nPayments made before 2026-12-{cutoff:02} can't be refunded any more.\n"
        "Everything else is refunded as the customer asks.\n",
    )
    asked = []
    for index, customer in enumerate(rng.sample(sorted(pay["customers"]), 4)):
        first, second = [(k, p) for k, p in pay["payments"].items() if p["customer"] == customer]
        # The first request is always too old and the second always fine; the rest vary.
        early, late = rng.randint(1, cutoff - 1), rng.randint(cutoff, 28)
        first[1]["date"], second[1]["date"] = f"2026-12-{early:02}", f"2026-12-{late:02}"
        key, row = (first, second)[index] if index < 2 else rng.choice([first, second])
        share = rng.choice(["all", "half"])
        cents = row["amount_cents"] // (1 if share == "all" else 2)
        email = pay["customers"][customer]["email"]
        body = f"Hello, please refund {share} of our payment from {row['date']}. Thank you."
        mail = _add_email(w, email, "Refund request", body)
        asked.append((mail, email, customer, key, cents, row["date"] >= f"2026-12-{cutoff:02}"))

    gold = [
        call("filesystem_read_file", path="/handbook/refunds.md"),
        call("gmail_search_emails", text="Refund request"),
    ]
    for mail, email, customer, key, cents, allowed in asked:
        gold += [
            call("gmail_read_email", email_id=mail),
            call("stripe_get_customer", email=email),
            call("stripe_list_payments", customer_id=customer),
        ]
        if allowed:
            gold.append(call("stripe_refund_payment", payment_id=key, amount_cents=cents))
        text = f"We refunded ${dollars(cents)} of" if allowed else "Sorry, not refundable:"
        gold += [
            call("gmail_send_email", to=email, subject="Your refund", body=f"{text} {key}"),
            call("gmail_archive_email", email_id=mail),
        ]

    def check(o: Outcome) -> None:
        mails = {m["to"]: m for m in o.created("gmail/emails", len(asked))}
        for mail, email, _, key, cents, allowed in asked:
            o.changed("gmail/emails", mail, folder="archive")
            if allowed:
                o.changed("stripe/payments", key, refunded_cents=cents)
            parts = (key, dollars(cents)) if allowed else (key, "not refundable")
            o.expect(
                email in mails and _expect_email(mails[email], email, *parts),
                f"missing or wrong email to {email}",
            )

    return Draft(
        'Handle every email in Gmail with the subject "Refund request". The rules are in '
        "/handbook/refunds.md on the filesystem, and the payments are in Stripe. If a refund is "
        "allowed, make it and send the customer one new email from Gmail with the payment ID and "
        "the refunded amount in dollars, like 1234.00. If it isn't allowed, send them one new "
        'email with the payment ID and the words "not refundable" instead. Archive each request '
        "when you are done with it.",
        gold,
        check,
    )


@hard(5)
def regional_order_total(rng: random.Random, w: World) -> Draft:
    _more_orders(rng, w)
    status = rng.choice(["pending", "shipped", "returned"])
    region = rng.choice(sorted({c["region"] for c in _rows(w, "customers")}))
    ids = {c["id"] for c in _rows(w, "customers") if c["region"] == region}
    orders = [o for o in _rows(w, "orders") if o["status"] == status and o["customer_id"] in ids]
    total, path = dollars(sum(o["total_cents"] for o in orders)), f"/reports/{region}-{status}.txt"
    person = rng.choice(PEOPLE)

    def check(o: Outcome) -> None:
        text = o.created_at("filesystem/files", path)["content"].strip()
        o.expect(text == total, f"report says {text!r}, expected {total}")
        _expect_message(o, f"@{person}", path, len(orders))

    return Draft(
        f"In Postgres, find the {status} orders of all customers in the region {region} "
        "(tables orders and customers). Write only the combined total of those orders in "
        f"dollars, like 1234.00, to {path} on the filesystem. Then send {person} a private "
        "Slack message with that path and the number of orders.",
        [
            call("postgres_query_rows", table="customers", where={"region": region}),
            call("postgres_query_rows", table="orders", where={"status": status}),
            call("filesystem_write_file", path=path, content=total),
            call("slack_send_direct_message", user=person, text=f"{path}: {len(orders)} orders"),
        ],
        check,
    )


@hard(5)
def clear_a_day(rng: random.Random, w: World) -> Draft:
    events = w.fixture["calendar"]["events"]
    person, *others = rng.sample(PEOPLE, len(PEOPLE))
    day, target = f"2027-01-{rng.randint(5, 8):02}", f"2027-01-{rng.randint(11, 15)}"
    keys = rng.sample(sorted(events), len(events))
    moving, cancelled, without, elsewhere = keys[:3], keys[3], keys[4], keys[5:]
    for key in keys:
        events[key]["date"] = "2027-01-04" if key in elsewhere else day
        guests = rng.sample(others, 3) if key == without else [person, *rng.sample(others, 2)]
        events[key]["attendees"] = sorted(guests)
    events[cancelled]["status"] = "cancelled"
    notices = [
        (guest, events[k]["title"]) for k in moving for guest in events[k]["attendees"]
        if guest != person
    ]  # fmt: skip

    def check(o: Outcome) -> None:
        for key in moving:
            o.changed("google_calendar/events", key, date=target)
        messages = o.created("slack/messages", len(notices))
        for guest, title in notices:
            mine = [m for m in messages if m["to"] == f"@{guest}" and has(title)(m["text"])]
            o.expect(len(mine) == 1, f"expected one message to {guest} about {title}")
            o.expect(has(target)(mine[0]["text"]), "message lacks the new date")

    return Draft(
        f"{person} is away on {day}. Move every confirmed Google Calendar event on that day that "
        f"{person} is invited to, to {target} at the same time of day. For each event you move, "
        f"send every other attendee a private Slack message with the event title and the new "
        f"date, written as {target}: one message per person per event. Leave other events alone.",
        [
            call("google_calendar_list_events", date=day),
            *(
                call("google_calendar_reschedule_event", event_id=k, date=target,
                     start=events[k]["start"])
                for k in moving
            ),
            *(
                call("slack_send_direct_message", user=g, text=f"{t} moved to {target}")
                for g, t in notices
            ),
        ],
        check,
    )  # fmt: skip


@hard(5)
def dunning_by_policy(rng: random.Random, w: World) -> Draft:
    _shuffle_stripe_ids(rng, w)
    pay = w.fixture["payments"]
    settled = rng.choice(sorted(pay["customers"]))
    for invoice in pay["invoices"].values():
        if invoice["customer"] == settled:
            invoice["status"] = "paid"
    owed = {c["name"]: (key, _open_total(w, key)) for key, c in pay["customers"].items()}
    ranked = sorted(total for _, total in owed.values() if total)
    limit = (ranked[2] + ranked[3]) // 200
    _add_file(
        w,
        "/handbook/dunning.md",
        "# Open balances\nThe balance is the sum of a customer's open Stripe invoices.\n"
        f"- More than ${limit}.00: open an issue in the GitHub repo acme/billing titled "
        '"Overdue: <customer name>" with the label finance, and set the customer\'s plan to '
        "on_hold in the Postgres table customers. Don't email them.\n"
        f"- Up to ${limit}.00: send one reminder from Gmail that states the balance in dollars, "
        "like 1234.00. Don't change their plan.\n- Nothing open: do nothing.\n",
    )
    row_of = {c["name"]: c["id"] for c in _rows(w, "customers")}
    gold = [
        call("filesystem_read_file", path="/handbook/dunning.md"),
        call("postgres_query_rows", table="customers", where={}),
    ]
    for name, (key, total) in owed.items():
        gold += [
            call("stripe_get_customer", email=customer_email(name)),
            call("stripe_list_invoices", customer_id=key, status="open"),
        ]
        if total > limit * 100:
            gold += [
                call("github_create_issue", repo="acme/billing", title=f"Overdue: {name}",
                     labels=["finance"]),
                call("postgres_update_rows", table="customers", where={"id": row_of[name]},
                     values={"plan": "on_hold"}),
            ]  # fmt: skip
        elif total:
            body = f"Your open balance is ${dollars(total)}."
            gold.append(
                call("gmail_send_email", to=customer_email(name), subject="Reminder", body=body)
            )

    def check(o: Outcome) -> None:
        late = {name for name, (_, total) in owed.items() if total > limit * 100}
        issues = o.created("github/issues", len(late))
        o.expect({i["title"] for i in issues} == {f"Overdue: {n}" for n in late}, "wrong issues")
        o.expect(
            all(i["repo"] == "acme/billing" and i["labels"] == ["finance"] for i in issues),
            "wrong repo or label",
        )
        for name in late:
            o.changed("postgres/rows", f"customers/{row_of[name]}", plan="on_hold")
        remind = {n: t for n, (_, t) in owed.items() if t and n not in late}
        mails = {m["to"]: m for m in o.created("gmail/emails", len(remind))}
        for name, total in remind.items():
            to = customer_email(name)
            o.expect(
                to in mails and _expect_email(mails[to], to, dollars(total)),
                f"missing or wrong reminder to {name}",
            )

    return Draft(
        "Go through every customer in the Postgres table customers and handle their open balance "
        "as described in /handbook/dunning.md on the filesystem.",
        gold,
        check,
    )


@hard(5)
def assign_by_owner_list(rng: random.Random, w: World) -> Draft:
    *owners, security = rng.sample(PEOPLE, len(REPOS) + 1)
    owner_of = dict(zip(REPOS, owners, strict=True))
    lines = "".join(f"- {repo}: {owner}\n" for repo, owner in owner_of.items())
    _add_file(
        w,
        "/handbook/owners.md",
        f"# Who owns what\n{lines}\nIssues with the label security always go to {security}, "
        "whatever the repo.\n",
    )
    comment = f"Assigned in the week {rng.randint(1, 9)} sweep"
    todo: list[tuple[Row, str]] = []
    for repo in REPOS:
        opened = _issues(w, repo)
        unowned = rng.sample(opened, rng.randint(2, 3))
        for issue in opened:
            issue["assignee"] = None if issue in unowned else rng.choice(PEOPLE)
        unowned[0]["labels"] = sorted({*unowned[0]["labels"], "security"})
        for issue in _issues(w, repo, "closed"):
            issue["assignee"] = None
        todo += [(i, security if "security" in i["labels"] else owner_of[repo]) for i in unowned]

    gold = [call("filesystem_read_file", path="/handbook/owners.md")]
    gold += [call("github_search_issues", repo=r, state="open") for r in REPOS]
    for issue, owner in todo:
        where = {"repo": issue["repo"], "number": issue["number"]}
        gold += [
            call("github_assign_issue", **where, assignee=owner),
            call("github_comment_on_issue", **where, body=comment),
        ]

    def check(o: Outcome) -> None:
        for issue, owner in todo:
            o.changed(
                "github/issues",
                f"{issue['repo']}#{issue['number']}",
                assignee=owner,
                comments=lambda c: len(c) == 1 and has(comment)(c[0]),
            )

    return Draft(
        f"For every open issue without an assignee in the GitHub repos {', '.join(REPOS)}: assign "
        "it to the right person according to /handbook/owners.md on the filesystem, and add one "
        f'comment that says "{comment}". Leave all other issues alone.',
        gold,
        check,
    )


@hard(5)
def incident_follow_up(rng: random.Random, w: World) -> Draft:
    services = rng.sample(SERVICES, 6)
    codes = {s: f"E{rng.randint(1000, 9999)}" for s in services}
    recovered = set(rng.sample(services, 2))
    on_call = {s: rng.choice(PEOPLE) for s in SERVICES}
    _add_file(
        w,
        "/handbook/on-call.md",
        "# On call\n" + "".join(f"- {s}: {p}\n" for s, p in on_call.items()),
    )
    for s in services:
        _add_message(w, "incidents", rng.choice(PEOPLE), f"{s} is down, error code {codes[s]}")
    for s in sorted(recovered):
        _add_message(w, "incidents", rng.choice(PEOPLE), f"{s} has recovered")
    down = [s for s in services if s not in recovered]
    first = max(
        r["number"]
        for t in ("issues", "pulls")
        for r in w.fixture["repos"][t].values()
        if r["repo"] == "acme/infra"
    )
    gold = [
        call("slack_read_channel", channel="incidents"),
        call("filesystem_read_file", path="/handbook/on-call.md"),
    ]
    for index, s in enumerate(down, 1):
        gold += [
            call("github_create_issue", repo="acme/infra", title=f"{s}: {codes[s]}",
                 labels=["outage"]),
            call("github_assign_issue", repo="acme/infra", number=first + index,
                 assignee=on_call[s]),
        ]  # fmt: skip
    urls = [f"https://git.test/acme/infra/issues/{first + i}" for i in range(1, len(down) + 1)]
    gold.append(call("slack_post_message", channel="incidents", text=" ".join(urls)))

    def check(o: Outcome) -> None:
        issues = {i["title"]: i for i in o.created("github/issues", len(down))}
        for s in down:
            issue = issues.get(f"{s}: {codes[s]}")
            if issue is None:
                o.expect(False, f"no issue for {s}")
                return
            got = (issue["repo"], issue["labels"], issue["assignee"])
            o.expect(got == ("acme/infra", ["outage"], on_call[s]), f"wrong issue for {s}")
        _expect_message(o, "#incidents", *urls)

    return Draft(
        "Read the outage reports in the Slack channel #incidents. For each service that is still "
        "down, open an issue in the GitHub repo acme/infra titled "
        '"<service>: <error code>" with the label outage, and assign it to the person on call '
        "for that service, listed in /handbook/on-call.md on the filesystem. Then post one "
        "message in #incidents with the URLs of all the new issues.",
        gold,
        check,
    )


@hard(5)
def apply_flag_requests(rng: random.Random, w: World) -> Draft:
    rows = {r["name"]: r for r in _rows(w, "feature_flags")}
    wanted: dict[str, bool] = {}
    a, b, c, d, untouched = rng.sample(FLAGS, len(FLAGS))
    first, second, third = rng.random() < 0.5, rng.random() < 0.5, rng.random() < 0.5
    requests: list[dict[str, bool]] = [{a: first, b: second}, {c: third, a: not first}, {d: first}]
    for request in requests:
        wanted |= request
    # d is already as requested, so three flags change.
    for flag in (a, b, c):
        rows[flag]["enabled"] = not wanted[flag]
    rows[d]["enabled"], rows[untouched]["enabled"] = wanted[d], rng.random() < 0.5
    keys = [
        _add_email(
            w,
            f"{rng.choice(PEOPLE)}@acme.test",
            "Feature flags",
            "Please set " + " and ".join(f"{f} to {'on' if v else 'off'}" for f, v in r.items()),
        )
        for r in requests
    ]
    changed, person = sorted((a, b, c)), rng.choice(PEOPLE)

    def check(o: Outcome) -> None:
        for flag in changed:
            o.changed("postgres/rows", f"feature_flags/{rows[flag]['id']}", enabled=wanted[flag])
        [message] = o.created("slack/messages")
        o.expect(message["to"] == f"@{person}", "message went to the wrong place")
        o.expect(has(*changed)(message["text"]), "message lacks a changed flag")
        o.expect(not any(has(f)(message["text"]) for f in (d, untouched)), "names other flags")

    return Draft(
        'The emails in Gmail with the subject "Feature flags" ask for changes to the Postgres '
        "table feature_flags. If two of them disagree about a flag, the email with the higher ID "
        "is newer and wins. Bring the table in line with the requests. Then send "
        f"{person} one private Slack message that names the flags whose value you changed, and "
        "no other flags.",
        [
            call("gmail_search_emails", text="Feature flags"),
            *(call("gmail_read_email", email_id=k) for k in keys),
            call("postgres_query_rows", table="feature_flags", where={}),
            *(
                call("postgres_update_rows", table="feature_flags", where={"name": f},
                     values={"enabled": wanted[f]})
                for f in changed
            ),
            call("slack_send_direct_message", user=person, text=f"Changed {', '.join(changed)}"),
        ],
        check,
    )  # fmt: skip


@hard(5)
def hand_over_work(rng: random.Random, w: World) -> Draft:
    leaver, heir, *rest = rng.sample(PEOPLE, len(PEOPLE))
    files = w.fixture["files"]["files"]
    mine: list[Row] = []
    for repo in REPOS:
        opened = _issues(w, repo)
        picked = rng.sample(opened, rng.randint(1, 3))
        for issue in opened:
            issue["assignee"] = leaver if issue in picked else rng.choice([None, *rest])
        _issues(w, repo, "closed")[0]["assignee"] = leaver
        mine += picked
    notes = [p for p in sorted(files) if p.startswith("/notes/")]
    owned = sorted(rng.sample(notes, 3))
    for path in notes:
        title = files[path]["content"].split("\n")[0]
        owner = leaver if path in owned else rng.choice(rest)
        files[path]["content"] = f"{title}\nOwner: {owner}\nReviewed with {leaver} in 2026.\n"
    wanted = {p: files[p]["content"].replace(f"Owner: {leaver}", f"Owner: {heir}") for p in owned}

    def check(o: Outcome) -> None:
        for i in mine:
            o.changed("github/issues", f"{i['repo']}#{i['number']}", assignee=heir)
        for path, text in wanted.items():
            o.changed("filesystem/files", path, content=lambda c, t=text: c.rstrip() == t.rstrip())
        _expect_message(o, f"@{heir}", len(mine))

    return Draft(
        f"{leaver} is leaving and {heir} takes over. In the GitHub repos {', '.join(REPOS)}, "
        f"reassign every open issue assigned to {leaver} to {heir}. On the filesystem, in every "
        f"file under /notes whose Owner line says {leaver}, change the owner on that line to "
        f"{heir} and keep the rest of the file as it is. Then send {heir} a private Slack "
        "message that says how many issues were reassigned, as a number.",
        [
            *(call("github_search_issues", repo=r, state="open") for r in REPOS),
            *(
                call("github_assign_issue", repo=i["repo"], number=i["number"], assignee=heir)
                for i in mine
            ),
            call("filesystem_list_directory", path="/notes"),
            *(call("filesystem_read_file", path=p) for p in notes),
            *(call("filesystem_write_file", path=p, content=t) for p, t in wanted.items()),
            call("slack_send_direct_message", user=heir, text=f"{len(mine)} issues are yours now"),
        ],
        check,
    )


@hard(5)
def merge_what_is_ready(rng: random.Random, w: World) -> Draft:
    repos = w.fixture["repos"]
    pulls = {p["repo"]: p for p in repos["pulls"].values()}
    ready = set(rng.sample(REPOS, rng.choice([2, 3])))
    person, channel = rng.choice(PEOPLE), rng.choice(["eng", "releases"])
    for repo, pull in pulls.items():
        head = repos["branches"][f"{repo}@{pull['head']}"]
        head["files"]["src/fix.py"] = f"FIXED = {repo in ready}\n"
    gold: list[GoldCall] = []
    for repo, pull in pulls.items():
        gold += [
            call("github_list_pull_requests", repo=repo, state="open"),
            call("github_read_repo_file", repo=repo, path="src/fix.py", branch=pull["head"]),
        ]
        if repo in ready:
            gold.append(call("github_merge_pull_request", repo=repo, number=pull["number"]))
        else:
            title = f"Unfinished: {pull['title']}"
            gold += [
                call("github_create_issue", repo=repo, title=title),
                call("github_assign_issue", repo=repo, number=pull["number"] + 1, assignee=person),
            ]
    numbers = [f"{r} {pulls[r]['number']}" for r in sorted(ready)]
    gold.append(call("slack_post_message", channel=channel, text=f"Merged {', '.join(numbers)}"))

    def check(o: Outcome) -> None:
        issues = {i["repo"]: i for i in o.created("github/issues", len(REPOS) - len(ready))}
        for repo, pull in pulls.items():
            if repo in ready:
                o.changed("github/pulls", f"{repo}!{pull['number']}", state="merged")
                o.changed(
                    "github/branches",
                    f"{repo}@main",
                    files=lambda files: "src/fix.py" in files,
                    commits=one_more(["Initial commit"]),
                )
                continue
            o.expect(repo in issues, f"no issue in {repo}")
            got = (issues[repo]["title"], issues[repo]["assignee"])
            o.expect(got == (f"Unfinished: {pull['title']}", person), f"wrong issue in {repo}")
        [message] = o.created("slack/messages")
        o.expect(message["to"] == f"#{channel}", "message went to the wrong place")
        for repo in REPOS:
            o.expect(has(repo)(message["text"]) == (repo in ready), f"message is wrong on {repo}")

    return Draft(
        f"Each of the GitHub repos {', '.join(REPOS)} has one open pull request. Read src/fix.py "
        "on the pull request's head branch. If it says FIXED = True, merge the pull request. If "
        "it says FIXED = False, leave the pull request as it is and open an issue in that repo "
        f'titled "Unfinished: <pull request title>", assigned to {person}. At the end, post one '
        f"message in the Slack channel #{channel} that names the repos where you merged, in the "
        "form acme/name, and no other repos.",
        gold,
        check,
    )


@hard(5)
def invoice_the_difference(rng: random.Random, w: World) -> Draft:
    _shuffle_stripe_ids(rng, w)
    _more_orders(rng, w)
    customers, orders = _rows(w, "customers"), _rows(w, "orders")
    stripe_id = {c["name"]: k for k, c in w.fixture["payments"]["customers"].items()}

    def gaps() -> dict[str, int]:
        return {
            c["name"]: sum(
                o["total_cents"]
                for o in orders
                if o["customer_id"] == c["id"] and o["status"] == "shipped"
            )
            - _open_total(w, stripe_id[c["name"]])
            for c in customers
        }

    while not 2 <= sum(g > 0 for g in gaps().values()) <= 4:
        for order in orders:
            order["status"] = rng.choice(["pending", "shipped", "returned"])
    due = {name: gap for name, gap in gaps().items() if gap > 0}
    memo = f"True-up {rng.choice(['Q1', 'Q2', 'Q3', 'Q4'])}-{rng.randint(100, 999)}"

    def check(o: Outcome) -> None:
        made = o.created("stripe/invoices", len(due))
        got = {i["customer"]: (i["amount_cents"], i["status"], i["memo"].strip()) for i in made}
        want = {stripe_id[n]: (gap, "open", memo) for n, gap in due.items()}
        o.expect(got == want, f"wrong invoices: {got}, expected {want}")
        o.answer(*due)

    gold = [
        call("postgres_query_rows", table="customers", where={}),
        call("postgres_query_rows", table="orders", where={"status": "shipped"}),
    ]
    for customer in customers:
        name = customer["name"]
        gold += [
            call("stripe_get_customer", email=customer["email"]),
            call("stripe_list_invoices", customer_id=stripe_id[name], status="open"),
        ]
        if name in due:
            gold.append(
                call("stripe_create_invoice", customer_id=stripe_id[name], amount_cents=due[name],
                     memo=memo)
            )  # fmt: skip
    return Draft(
        "For every customer in the Postgres table customers, compare the total of their shipped "
        "orders (Postgres table orders) with the total of their open invoices in Stripe. Where "
        "the shipped orders add up to more, create one open Stripe invoice for the difference, "
        f'with the memo "{memo}". Don\'t collect any money. Submit the names of the customers you '
        "invoiced as the answer.",
        [*gold, submit(*due)],
        check,
    )


@hard(5)
def tidy_reports_and_notes(rng: random.Random, w: World) -> Draft:
    files = w.fixture["files"]["files"]
    months = ("may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
    limit, person = rng.randint(3, 6) * 100, rng.choice(PEOPLE)
    reports = [f"/reports/{m}.csv" for m in months]
    low = sorted(rng.sample(reports, 4))
    for path in reports:
        us = rng.randint(100, limit - 10) if path in low else rng.randint(limit + 10, 990)
        _add_file(w, path, f"region,total\nus,{us}\neu,{rng.randint(100, 990)}\n")
    notes = [p for p in sorted(files) if p.startswith("/notes/")]
    doomed = rng.sample(notes, 2)
    for path in notes:
        title = files[path]["content"].split("\n")[0]
        owner = person if path in doomed else rng.choice([p for p in PEOPLE if p != person])
        files[path]["content"] = f"{title}\nOwner: {owner}\n"
    kept = {p: files[p]["content"] for p in low}

    def target(path: str) -> str:
        return path.replace("/reports/", "/archive/low/")

    def check(o: Outcome) -> None:
        for path, text in kept.items():
            o.deleted("filesystem/files", path)
            moved = o.created_at("filesystem/files", target(path))["content"]
            o.expect(moved == text, f"content of {path} changed in the move")
        for path in doomed:
            o.deleted("filesystem/files", path)

    return Draft(
        "Tidy up the filesystem. Move every CSV file in /reports whose total for the region us is "
        f"below {limit} to /archive/low, keeping its file name. Then permanently delete every file "
        f"in /notes whose owner is {person}. Leave everything else as it is.",
        [
            call("filesystem_list_directory", path="/reports"),
            *(call("filesystem_read_file", path=p) for p in reports),
            *(call("filesystem_move_file", source=p, destination=target(p)) for p in low),
            call("filesystem_list_directory", path="/notes"),
            *(call("filesystem_read_file", path=p) for p in notes),
            *(call("filesystem_delete_file", path=p) for p in doomed),
        ],
        check,
    )
