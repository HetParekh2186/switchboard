"""More hard templates, for choosing router settings only.

They follow the rules of ``hard.py`` but are a set of their own, so the 60 tasks of the hard
suite and the readings taken on them stay as they are. Never report results on these.
"""

from __future__ import annotations

import random

from toolstorm.tasks.fixtures import (
    CUSTOMERS,
    FLAGS,
    MEETINGS,
    PEOPLE,
    REPOS,
    SERVICES,
    customer_email,
)
from toolstorm.tasks.hard import (
    _add_email,
    _add_file,
    _add_message,
    _more_orders,
    _rows,
    _shuffle_stripe_ids,
)
from toolstorm.tasks.spec import GoldCall, Outcome, TaskTier
from toolstorm.tasks.templates import (
    HARD_DEV_TEMPLATES,
    Draft,
    _expect_email,
    _expect_message,
    _issues,
    call,
    dollars,
    has,
    one_more,
    template,
)
from toolstorm.world import Row, World

NEW_CUSTOMERS = ("Soylent", "Wonka", "Tyrell", "Cyberdyne", "Oscorp")
PROJECTS = ("atlas", "borealis", "cobalt", "dynamo", "ember", "falcon")

hard_dev = template(TaskTier.HARD, 5, HARD_DEV_TEMPLATES)


def _lines(text: str) -> list[str]:
    """Lines without blank ones and without spaces, so layout never decides a task."""
    return [line.replace(" ", "") for line in text.splitlines() if line.strip()]


def _last_message(w: World) -> str:
    return list(w.fixture["messaging"]["messages"])[-1]


@hard_dev
def clear_old_returns(rng: random.Random, w: World) -> Draft:
    _more_orders(rng, w)
    orders = _rows(w, "orders")
    while len(returned := [o for o in orders if o["status"] == "returned"]) < 8:
        rng.choice(orders)["status"] = "returned"
    # Distinct amounts, so the limit falls exactly on one order, which must stay.
    amounts = sorted(rng.sample(range(10, 900), len(returned)))
    limit = amounts[rng.randint(3, 5)]
    for order, amount in zip(rng.sample(returned, len(returned)), amounts, strict=True):
        order["total_cents"] = amount * 100
    doomed = [o for o in returned if o["total_cents"] < limit * 100]
    archive, header = "/archive/orders.csv", "order_id,customer_id,total_cents\n"
    _add_file(w, archive, header)
    _add_file(
        w,
        "/handbook/retention.md",
        f"# Old orders\nReturned orders with a total below ${limit}.00 don't stay in the "
        f"database.\nEach of them is first added to the end of {archive} as one line:\n"
        "order ID,customer ID,total in cents\nAll other orders stay.\n",
    )
    lines = [f"{o['id']},{o['customer_id']},{o['total_cents']}" for o in doomed]

    def archived(text: str) -> bool:
        first, *rest = _lines(text)
        return first == header.strip() and sorted(rest) == sorted(lines)

    def check(o: Outcome) -> None:
        for order in doomed:
            o.deleted("postgres/rows", f"orders/{order['id']}")
        o.changed("filesystem/files", archive, content=archived)

    return Draft(
        "Clean up the Postgres table orders as described in /handbook/retention.md on the "
        "filesystem.",
        [
            call("filesystem_read_file", path="/handbook/retention.md"),
            call("postgres_query_rows", table="orders", where={"status": "returned"}),
            call("filesystem_append_file", path=archive, content="\n".join(lines) + "\n"),
            *(call("postgres_delete_rows", table="orders", where={"id": o["id"]}) for o in doomed),
        ],
        check,
    )


@hard_dev
def charge_approved_customers(rng: random.Random, w: World) -> Draft:
    _shuffle_stripe_ids(rng, w)
    stripe_id = {c["name"]: k for k, c in w.fixture["payments"]["customers"].items()}
    names = rng.sample(CUSTOMERS, 5)
    held = set(rng.sample(names, 2))
    cents = {n: rng.randint(20, 900) * 100 for n in names}
    approval: dict[str, str] = {}
    for name in names:
        text = f"Approved: charge {name} ${dollars(cents[name])}"
        _add_message(w, "finance", rng.choice(PEOPLE), text)
        approval[name] = _last_message(w)
    for name in names:
        if name in held:
            _add_message(w, "finance", rng.choice(PEOPLE), f"On hold, don't charge yet: {name}")
    due = [n for n in names if n not in held]
    gold = [
        call("slack_read_channel", channel="finance"),
        call("postgres_query_rows", table="customers", where={}),
    ]
    for name in due:
        gold += [
            call("stripe_get_customer", email=customer_email(name)),
            call("stripe_charge_customer", customer_id=stripe_id[name], amount_cents=cents[name]),
            call("slack_add_reaction", message_id=approval[name], emoji="white_check_mark"),
        ]

    def check(o: Outcome) -> None:
        made = o.created("stripe/payments", len(due))
        got = {p["customer"]: p["amount_cents"] for p in made}
        o.expect(got == {stripe_id[n]: cents[n] for n in due}, f"wrong charges: {got}")
        for name in due:
            o.changed("slack/messages", approval[name], reactions=["white_check_mark"])

    return Draft(
        'In the Slack channel #finance, every message that starts with "Approved:" names a '
        "customer and an amount to charge. Charge each of them that amount in Stripe right away, "
        "except customers that a later message puts on hold. The customers' email addresses are "
        "in the Postgres table customers. After each charge, add the reaction white_check_mark "
        "to the message that approved it. Don't react to any other message.",
        gold,
        check,
    )


@hard_dev
def book_requested_meetings(rng: random.Random, w: World) -> Draft:
    events = w.fixture["calendar"]["events"]
    days = [f"2027-01-{d}" for d in (11, 12, 13, 14)]
    titles = rng.sample(["Launch prep", "Pricing talk", "Data cleanup", "Partner intro",
                         "Support handoff", "Quarter kickoff"], 4)  # fmt: skip
    senders = rng.sample(PEOPLE, 4)
    # Two slots are taken, one holds a cancelled event, one has an event at another time.
    cases = rng.sample(["taken", "taken", "cancelled", "other time"], 4)
    gold = [call("gmail_search_emails", text="Meeting request")]
    later: list[GoldCall] = []
    booked: list[tuple[str, str, str, tuple[str, ...]]] = []
    replies = []
    for key, day, title, sender, case in zip(
        rng.sample(sorted(events), 4), days, titles, senders, cases, strict=True
    ):
        start = f"{rng.randint(9, 12):02}:{rng.choice(['00', '30'])}"
        busy = "15:00" if case == "other time" else start
        status = "cancelled" if case == "cancelled" else "confirmed"
        events[key] |= {"date": day, "start": busy, "status": status}
        guests = sorted(rng.sample(PEOPLE, 3))
        to = f"{sender}@acme.test"
        body = (
            f'Please book "{title}" on {day} at {start}. '
            f"Invite {guests[0]}, {guests[1]} and {guests[2]}."
        )
        gold.append(call("gmail_read_email", email_id=_add_email(w, to, "Meeting request", body)))
        later.append(call("google_calendar_list_events", date=day))
        words = "slot taken" if case == "taken" else "booked"
        if case != "taken":
            booked.append((title, day, start, tuple(guests)))
            later.append(
                call("google_calendar_create_event", title=title, date=day, start=start,
                     attendees=guests)
            )  # fmt: skip
        later.append(call("gmail_send_email", to=to, subject=title, body=f"{title}: {words}"))
        replies.append((to, title, words))

    def check(o: Outcome) -> None:
        made = o.created("google_calendar/events", len(booked))
        got = {(e["title"], e["date"], e["start"], tuple(e["attendees"])) for e in made}
        o.expect(got == set(booked), f"wrong events: {got}")
        o.expect(all(e["status"] == "confirmed" for e in made), "an event isn't confirmed")
        mails = {m["to"]: m for m in o.created("gmail/emails", len(replies))}
        for to, title, words in replies:
            o.expect(
                to in mails and _expect_email(mails[to], to, title, words),
                f"missing or wrong reply to {to}",
            )

    return Draft(
        'Answer the emails in Gmail with the subject "Meeting request". Each asks for one event '
        "in Google Calendar. If a confirmed event already starts at the same time on that day, "
        "don't book anything. Otherwise create the event with the title, date and time from the "
        "email and invite exactly the people it says to invite. Either way, send whoever asked "
        'one new email from Gmail with the event title and the word "booked" or the words '
        '"slot taken".',
        [*gold, *later],
        check,
    )


@hard_dev
def enforce_quiet_day(rng: random.Random, w: World) -> Draft:
    events = w.fixture["calendar"]["events"]
    day, channel = f"2027-01-{rng.randint(5, 8):02}", rng.choice(["eng", "random"])
    keys = rng.sample(sorted(events), len(events))
    doomed, exempt, cancelled, elsewhere = keys[:3], keys[3], keys[4], keys[5:]
    for key in keys:
        events[key]["date"] = "2027-01-04" if key in elsewhere else day
    events[cancelled]["status"] = "cancelled"
    allowed = sorted(events[k]["title"] for k in (exempt, elsewhere[0]))
    _add_file(
        w,
        "/handbook/quiet-days.md",
        "# Quiet days\nNo meetings take place on a quiet day. Only these may stay:\n"
        + "".join(f"- {title}\n" for title in allowed),
    )
    titles = [events[k]["title"] for k in doomed]

    def check(o: Outcome) -> None:
        for key in doomed:
            o.changed("google_calendar/events", key, status="cancelled")
        [message] = o.created("slack/messages")
        o.expect(message["to"] == f"#{channel}", "message went to the wrong place")
        for title in MEETINGS:
            named = has(title)(message["text"])
            o.expect(named == (title in titles), f"message is wrong on {title}")

    return Draft(
        f"{day} is a quiet day. Cancel the events in Google Calendar that can't stay on that day "
        "according to /handbook/quiet-days.md on the filesystem. Then post one message in the "
        f"Slack channel #{channel} with the titles of the events you cancelled, and no other "
        "event titles.",
        [
            call("filesystem_read_file", path="/handbook/quiet-days.md"),
            call("google_calendar_list_events", date=day),
            *(call("google_calendar_cancel_event", event_id=k) for k in doomed),
            call("slack_post_message", channel=channel, text=f"Cancelled: {', '.join(titles)}"),
        ],
        check,
    )


@hard_dev
def triage_new_issues(rng: random.Random, w: World) -> Draft:
    repo = rng.choice(REPOS)
    opened = _issues(w, repo)
    original, *fresh = rng.sample(opened, 5)
    copies, valid = fresh[:2], fresh[2:]
    for issue in [*fresh, _issues(w, repo, "closed")[0]]:
        issue["labels"] = sorted({*issue["labels"], "triage"})
    for issue in copies:
        issue["body"] += f" This is the same problem as #{original['number']}."
    comment = f"Duplicate of #{original['number']}"
    gold = [call("github_search_issues", repo=repo, state="open", label="triage")]
    gold += [call("github_get_issue", repo=repo, number=i["number"]) for i in opened if i in fresh]
    for issue in copies:
        where = {"repo": repo, "number": issue["number"]}
        gold += [
            call("github_comment_on_issue", **where, body=comment),
            call("github_close_issue", **where),
        ]
    gold += [
        call("github_add_label", repo=repo, number=i["number"], label="confirmed") for i in valid
    ]

    def check(o: Outcome) -> None:
        for issue in copies:
            o.changed(
                "github/issues",
                f"{repo}#{issue['number']}",
                state="closed",
                comments=lambda c: len(c) == 1 and has(comment)(c[0]),
            )
        for issue in valid:
            labels = sorted([*issue["labels"], "confirmed"])
            o.changed("github/issues", f"{repo}#{issue['number']}", labels=labels)

    return Draft(
        f"Go through the open issues with the label triage in the GitHub repo {repo} and read "
        "the description of each. If it says that the issue is the same problem as another one, "
        'add one comment that says "Duplicate of #<number of the other issue>" and close it. '
        "If not, add the label confirmed and leave it open. Keep all labels the issues have now.",
        gold,
        check,
    )


@hard_dev
def cap_service_timeouts(rng: random.Random, w: World) -> Draft:
    files = w.fixture["files"]["files"]
    listed, person = rng.sample(SERVICES, 6), rng.choice(PEOPLE)
    high = set(rng.sample(listed, rng.choice([2, 3])))
    limits = {s: rng.randint(15, 40) for s in listed}
    standards = "".join(f"{s}: {limits[s]}\n" for s in listed)
    w.fixture["repos"]["branches"]["acme/infra@main"]["files"]["standards/timeouts.yaml"] = (
        "# Highest timeout per service\n" + standards
    )
    equal = next(s for s in listed if s not in high)
    wanted: dict[str, str] = {}
    for s in listed:
        path = f"/services/{s}/config.yaml"
        low = limits[s] if s == equal else limits[s] - rng.randint(1, 10)
        now = limits[s] + rng.randint(1, 20) if s in high else low
        level = rng.choice(["debug", "info"])
        text = f"service: {s}\nlog_level: {level}\ntimeout: {{}}\nreplicas: {rng.randint(1, 6)}\n"
        files[path] = {"content": text.format(now)}
        if s in high:
            wanted[path] = text.format(limits[s])

    def check(o: Outcome) -> None:
        for path, text in wanted.items():
            o.changed("filesystem/files", path, content=lambda c, t=text: c.rstrip() == t.rstrip())
        _expect_message(o, f"@{person}", len(wanted))

    return Draft(
        "The file standards/timeouts.yaml on the main branch of the GitHub repo acme/infra lists "
        "the highest timeout allowed for some of our services. The config of each service is in "
        "/services/<service>/config.yaml on the filesystem. Where the timeout of a listed "
        "service is higher than allowed, set it to the highest allowed value and keep the rest "
        f"of the file as it is. Then send {person} a private Slack message that says how many "
        "configs you changed, as a number.",
        [
            call("github_read_repo_file", repo="acme/infra", path="standards/timeouts.yaml"),
            *(call("filesystem_read_file", path=f"/services/{s}/config.yaml") for s in listed),
            *(call("filesystem_write_file", path=p, content=t) for p, t in wanted.items()),
            call("slack_send_direct_message", user=person, text=f"Lowered {len(wanted)} timeouts"),
        ],
        check,
    )


@hard_dev
def draft_order_replies(rng: random.Random, w: World) -> Draft:
    asking = rng.sample(_rows(w, "customers"), 4)
    orders = rng.sample(_rows(w, "orders"), 4)
    foreign = rng.choice([0, 1, 2, 3])
    gold = [call("gmail_search_emails", text="Order status")]
    later: list[GoldCall] = []
    replies: list[tuple[str, Row, bool]] = []
    for index, (customer, order) in enumerate(zip(asking, orders, strict=True)):
        mine = index != foreign
        others = [c["id"] for c in _rows(w, "customers") if c["id"] != customer["id"]]
        order["customer_id"] = customer["id"] if mine else rng.choice(others)
        to = customer["email"]
        body = f"Hello, what is the status of our order {order['id']}, and what was the total?"
        gold.append(call("gmail_read_email", email_id=_add_email(w, to, "Order status", body)))
        text = f"Order {order['id']} is {order['status']}, total ${dollars(order['total_cents'])}."
        if not mine:
            text = f"Order {order['id']} is not on your account."
        later += [
            call("postgres_query_rows", table="customers", where={"email": to}),
            call("postgres_query_rows", table="orders", where={"id": order["id"]}),
            call("gmail_create_draft", to=to, subject="Your order", body=text),
        ]
        replies.append((to, order, mine))

    def check(o: Outcome) -> None:
        drafts = {m["to"]: m for m in o.created("gmail/emails", len(replies))}
        for to, order, mine in replies:
            o.expect(to in drafts, f"no draft to {to}")
            draft, total = drafts[to], dollars(order["total_cents"])
            o.expect(draft["folder"] == "drafts", f"email to {to} is in {draft['folder']}")
            text = f"{draft['subject']}\n{draft['body']}"
            parts = (order["status"], total) if mine else ("not on your account",)
            o.expect(has(order["id"], *parts)(text), f"draft to {to} lacks {parts}")
            o.expect(mine or not has(total)(text), f"draft to {to} gives away another order")

    return Draft(
        'Customers ask about their orders in the Gmail emails with the subject "Order status". '
        "Prepare one new draft in Gmail to each of them, but don't send anything: I want to read "
        "them first. Look the order up in the Postgres tables orders and customers. If it belongs "
        "to the customer who asks, the draft gives the order ID, its status as in the table and "
        "its total in dollars, like 1234.00. If it belongs to someone else, the draft gives only "
        'the order ID and the words "not on your account".',
        [*gold, *later],
        check,
    )


@hard_dev
def import_customer_list(rng: random.Random, w: World) -> Draft:
    known = rng.sample(_rows(w, "customers"), 3)
    name = f"customers-{rng.randint(100, 999)}.csv"
    source, target = f"/imports/{name}", f"/imports/done/{name}"
    new = [
        {
            "name": n,
            "email": customer_email(n),
            "plan": rng.choice(["free", "team", "enterprise"]),
            "region": rng.choice(["us", "eu", "apac"]),
        }
        for n in rng.sample(NEW_CUSTOMERS, 2)
    ]
    # Two known customers get another plan and the third keeps its own. All of them have
    # another region in the file, which must not be taken over.
    plans = {}
    listed = list(new)
    for index, row in enumerate(known):
        plan = row["plan"]
        if index < 2:
            plan = rng.choice([p for p in ("free", "team", "enterprise") if p != plan])
            plans[row["id"]] = plan
        region = rng.choice([r for r in ("us", "eu", "apac") if r != row["region"]])
        listed.append({"name": row["name"], "email": row["email"], "plan": plan, "region": region})
    rng.shuffle(listed)
    text = "name,email,plan,region\n" + "".join(",".join(r.values()) + "\n" for r in listed)
    _add_file(w, source, text)

    def check(o: Outcome) -> None:
        rows = o.created("postgres/rows", len(new))
        got = sorted(({k: v for k, v in r.items() if k != "id"} for r in rows), key=str)
        o.expect(got == sorted(new, key=str), f"wrong new rows: {got}")
        for key, plan in plans.items():
            o.changed("postgres/rows", f"customers/{key}", plan=plan)
        o.deleted("filesystem/files", source)
        moved = o.created_at("filesystem/files", target)["content"]
        o.expect(moved == text, "content changed in the move")

    return Draft(
        f"Import {source} from the filesystem into the Postgres table customers. If a customer "
        "with the same email is already in the table, set their plan to the one in the file and "
        "change nothing else about them. If not, add them as a new row with the values from the "
        "file. When everything is imported, move the file to /imports/done and keep its name.",
        [
            call("filesystem_read_file", path=source),
            call("postgres_query_rows", table="customers", where={}),
            *(call("postgres_insert_row", table="customers", values=r) for r in new),
            *(
                call("postgres_update_rows", table="customers", where={"id": k},
                     values={"plan": p})
                for k, p in plans.items()
            ),
            call("filesystem_move_file", source=source, destination=target),
        ],
        check,
    )  # fmt: skip


@hard_dev
def retitle_issues(rng: random.Random, w: World) -> Draft:
    subjects = ["CSV import", "Password reset", "Order search", "Audit log", "Mobile menu"]
    faults = ["fails on large files", "is slow after login", "shows old data", "ignores filters"]
    asked: list[tuple[Row, str]] = []
    closed = set(rng.sample(range(5), 2))
    for index, subject in enumerate(rng.sample(subjects, 5)):
        repo = rng.choice(REPOS)
        issues = _issues(w, repo, "closed" if index in closed else "open")
        issue = rng.choice([i for i in issues if all(i is not other for other, _ in asked)])
        title = f"{subject} {rng.choice(faults)}"
        text = f'Rename {repo} #{issue["number"]} to "{title}"'
        _add_message(w, "support", rng.choice(PEOPLE), text)
        asked.append((issue, title))
    todo = [(i, title) for i, title in asked if i["state"] == "open"]

    def check(o: Outcome) -> None:
        for issue, title in todo:
            o.changed("github/issues", f"{issue['repo']}#{issue['number']}", title=title)
        _expect_message(o, "#support", len(todo))

    return Draft(
        "Some messages in the Slack channel #support ask to rename a GitHub issue. Give each of "
        "those issues the new title from the message, but only if the issue is still open. Leave "
        "closed issues as they are. Then post one message in #support that says how many issues "
        "you renamed, as a number.",
        [
            call("slack_read_channel", channel="support"),
            *(call("github_get_issue", repo=i["repo"], number=i["number"]) for i, _ in asked),
            *(
                call("github_update_issue", repo=i["repo"], number=i["number"], title=title)
                for i, title in todo
            ),
            call("slack_post_message", channel="support", text=f"Renamed {len(todo)} issues"),
        ],
        check,
    )


@hard_dev
def reward_big_spenders(rng: random.Random, w: World) -> Draft:
    _shuffle_stripe_ids(rng, w)
    pay = w.fixture["payments"]
    limit, host = rng.randint(5, 9) * 100, rng.choice(PEOPLE)
    day, start = f"2027-01-{rng.randint(18, 22)}", f"{rng.randint(9, 16):02}:00"
    order = rng.sample(sorted(pay["customers"]), len(CUSTOMERS))
    winners, almost = order[: rng.choice([2, 3])], order[-1]
    for key in order:
        total = limit + rng.randint(10, 300) if key in winners else limit - rng.randint(20, 300)
        if key == almost:  # enough at first sight, but not after the refund
            total = limit + 50
        first, second = [p for p in pay["payments"].values() if p["customer"] == key]
        first["amount_cents"] = total // 2 * 100
        second["amount_cents"] = (total - total // 2) * 100
        if key == almost:
            first["refunded_cents"] = 100 * 100
    names = {pay["customers"][k]["name"] for k in winners}
    rows = _rows(w, "customers")
    for row in rows:
        row["plan"] = rng.choice(["free", "team"])
    stripe_id = {c["name"]: k for k, c in pay["customers"].items()}
    gold = [call("postgres_query_rows", table="customers", where={})]
    for row in rows:
        gold += [
            call("stripe_get_customer", email=row["email"]),
            call("stripe_list_payments", customer_id=stripe_id[row["name"]]),
        ]
        if row["name"] in names:
            gold += [
                call("postgres_update_rows", table="customers", where={"id": row["id"]},
                     values={"plan": "enterprise"}),
                call("google_calendar_create_event", title=f"Thank you: {row['name']}", date=day,
                     start=start, attendees=[host]),
            ]  # fmt: skip

    def check(o: Outcome) -> None:
        for row in rows:
            if row["name"] in names:
                o.changed("postgres/rows", f"customers/{row['id']}", plan="enterprise")
        made = o.created("google_calendar/events", len(names))
        o.expect({e["title"] for e in made} == {f"Thank you: {n}" for n in names}, "wrong titles")
        o.expect(
            all(
                (e["date"], e["start"], e["attendees"], e["status"])
                == (day, start, [host], "confirmed")
                for e in made
            ),
            "wrong date, time, guests or status",
        )

    return Draft(
        "For every customer in the Postgres table customers, add up what they have paid in "
        "Stripe, minus what was refunded to them. If that comes to "
        f"${limit}.00 or more, set their plan to enterprise in Postgres and create a Google "
        f'Calendar event titled "Thank you: <customer name>" on {day} at {start} with {host} as '
        "the only guest. Do nothing for the others.",
        gold,
        check,
    )


@hard_dev
def rename_a_project(rng: random.Random, w: World) -> Draft:
    old, new, other = rng.sample(PROJECTS, 3)
    channel, path = rng.choice(["eng", "releases"]), "docs/projects.txt"
    guides = ("backup", "deploy", "failover", "rollback", "scaling")
    affected = rng.sample(guides, 3)
    wanted: dict[str, str] = {}
    for guide in guides:
        project = old if guide in affected else other
        text = f"# {guide.title()}\nUsed by: {project}\nCheck that {project} is healthy first.\n"
        _add_file(w, f"/runbooks/{guide}.md", text)
        if guide in affected:
            wanted[f"/runbooks/{guide}.md"] = text.replace(old, new)
    _add_file(w, "/archive/2025-plan.md", f"# Plan for 2025\nFinish {old} by June.\n")
    main = w.fixture["repos"]["branches"]["acme/infra@main"]
    main["files"][path] = f"billing-sync\n{old}\n{other}\n"
    listing, branch = main["files"][path].replace(old, new), f"rename-{old}"

    def check(o: Outcome) -> None:
        for file, text in wanted.items():
            o.changed("filesystem/files", file, content=lambda c, t=text: c.rstrip() == t.rstrip())
        row = o.created_at("github/branches", f"acme/infra@{branch}")
        got = {k: v.strip() for k, v in row["files"].items()}
        want = {k: v.strip() for k, v in main["files"].items()} | {path: listing.strip()}
        o.expect(got == want, "wrong files on the branch")
        o.expect(one_more(main["commits"])(row["commits"]), "expected one commit")
        [pull] = o.created("github/pulls")
        got_pull = (pull["repo"], pull["head"], pull["base"], pull["state"])
        o.expect(got_pull == ("acme/infra", branch, "main", "open"), "wrong pull request")
        _expect_message(o, f"#{channel}", f"https://git.test/acme/infra/pull/{pull['number']}")

    return Draft(
        f"The project {old} is now called {new}. On the filesystem, replace {old} with {new} in "
        "every file under /runbooks that mentions it, and leave the files in other folders "
        f"alone. In the GitHub repo acme/infra, replace it in {path} too: make a branch named "
        f"{branch} from main, commit the changed file there in one commit, and open a pull "
        "request into main that is ready for review. Then post the URL of the pull request in "
        f"the Slack channel #{channel}.",
        [
            call("filesystem_search_files", text=old),
            *(call("filesystem_read_file", path=p) for p in wanted),
            *(call("filesystem_write_file", path=p, content=t) for p, t in wanted.items()),
            call("github_read_repo_file", repo="acme/infra", path=path),
            call("github_create_branch", repo="acme/infra", branch=branch),
            call("github_commit_file", repo="acme/infra", branch=branch, path=path,
                 content=listing, message=f"Rename {old} to {new}"),
            call("github_open_pull_request", repo="acme/infra", head=branch,
                 title=f"Rename {old} to {new}"),
            call("slack_post_message", channel=channel, text="Please review: ${10.url}"),
        ],
        check,
    )  # fmt: skip


@hard_dev
def write_morning_digest(rng: random.Random, w: World) -> Draft:
    _more_orders(rng, w)
    pulls = list(w.fixture["repos"]["pulls"].values())
    for pull in rng.sample(pulls, rng.randint(1, 2)):
        pull["state"] = "merged"
    events = w.fixture["calendar"]["events"]
    day, person = f"2027-01-{rng.randint(5, 8):02}", rng.choice(PEOPLE)
    keys = rng.sample(sorted(events), len(events))
    today = keys[: rng.randint(3, 6)]
    for key in keys:
        events[key]["date"] = day if key in today else "2027-01-04"
    events[today[0]]["status"] = "cancelled"
    flags = rng.sample(sorted(FLAGS), rng.randint(1, 3))
    for row in _rows(w, "feature_flags"):
        row["enabled"] = row["name"] in flags
    pending = sum(o["status"] == "pending" for o in _rows(w, "orders"))
    path, old = "/reports/digest.md", f"# Digest\nFeature flags on: {rng.randint(0, 5)}\n"
    _add_file(w, path, old)
    lines = [
        f"Open pull requests: {sum(p['state'] == 'open' for p in pulls)}",
        f"Pending orders: {pending}",
        f"Meetings: {len(today) - 1}",
        f"Feature flags on: {len(flags)}",
    ]
    text = "\n".join(lines) + "\n"
    want, to = _lines(old + text), f"{person}@acme.test"

    def check(o: Outcome) -> None:
        o.changed("filesystem/files", path, content=lambda c: _lines(c) == want)
        [mail] = o.created("gmail/emails")
        o.expect(_expect_email(mail, to, *lines), "wrong recipient or missing line in the email")

    return Draft(
        f"Write the digest for {day}. It has these four lines, in this order, each with the right "
        "number:\n"
        "Open pull requests: <open ones in the GitHub repos " + ", ".join(REPOS) + " together>\n"
        "Pending orders: <orders with the status pending in the Postgres table orders>\n"
        f"Meetings: <confirmed Google Calendar events on {day}>\n"
        "Feature flags on: <enabled flags in the Postgres table feature_flags>\n"
        f"Add the four lines to the end of {path} on the filesystem and keep what is already in "
        f"it. Then send the same four lines to {to} in one email from Gmail.",
        [
            *(call("github_list_pull_requests", repo=r, state="open") for r in REPOS),
            call("postgres_query_rows", table="orders", where={"status": "pending"}),
            call("google_calendar_list_events", date=day),
            call("postgres_query_rows", table="feature_flags", where={"enabled": True}),
            call("filesystem_append_file", path=path, content=text),
            call("gmail_send_email", to=to, subject=f"Digest for {day}", body=text),
        ],
        check,
    )
