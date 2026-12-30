"""Twelve more hard templates for choosing router settings, never for reporting.

Together they need every real tool that no other hard dev template uses. Requests often name the
effect ("give the money back") instead of the tool, and the rules may be in a chat, an email or a
repository. They are a set of their own, because ``hard_dev.py`` has been tuned on.
"""

from __future__ import annotations

import random
import re

from toolstorm.tasks.fixtures import MEETINGS, PEOPLE, REPOS, SERVICES, customer_email
from toolstorm.tasks.hard import (
    _add_email,
    _add_file,
    _add_message,
    _rows,
    _shuffle_stripe_ids,
)
from toolstorm.tasks.hard_dev import _last_message, _lines
from toolstorm.tasks.spec import GoldCall, Outcome, TaskTier
from toolstorm.tasks.templates import (
    HARD_DEV2_TEMPLATES,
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

hard_dev2 = template(TaskTier.HARD, 5, HARD_DEV2_TEMPLATES)


def _stripe_ids(w: World) -> dict[str, str]:
    return {c["name"]: k for k, c in w.fixture["payments"]["customers"].items()}


def _pull_of(w: World, repo: str) -> tuple[str, Row]:
    pulls = w.fixture["repos"]["pulls"]
    return next((key, p) for key, p in pulls.items() if p["repo"] == repo)


def _expect_merged(o: Outcome, w: World, repo: str) -> None:
    key, pull = _pull_of(w, repo)
    branches = w.fixture["repos"]["branches"]
    main, head = branches[f"{repo}@main"], branches[f"{repo}@{pull['head']}"]
    o.changed("github/pulls", key, state="merged")
    o.changed(
        "github/branches",
        f"{repo}@main",
        files={**main["files"], **head["files"]},
        commits=one_more(main["commits"]),
    )


@hard_dev2
def undo_double_billing(rng: random.Random, w: World) -> Draft:
    _shuffle_stripe_ids(rng, w)
    payments, stripe_id = w.fixture["payments"]["payments"], _stripe_ids(w)
    rows = _rows(w, "customers")
    cases = ["double", "double", rng.choice(["double", "none"]), "settled", "other day", "none"]
    doubled: list[str] = []
    for name, case in zip(rng.sample(sorted(stripe_id), 6), cases, strict=True):
        first, second = [k for k, p in payments.items() if p["customer"] == stripe_id[name]]
        amount = rng.randint(20, 500) * 100
        payments[first]["amount_cents"] = amount
        payments[second]["amount_cents"] = amount if case != "none" else amount + 1500
        if case != "other day":
            payments[second]["date"] = payments[first]["date"]
        if case == "settled":
            payments[rng.choice([first, second])]["refunded_cents"] = amount
        if case == "double":
            doubled.append(second)
    total = sum(payments[k]["amount_cents"] for k in doubled)
    gold = [call("postgres_query_rows", table="customers", where={})]
    for row in rows:
        gold += [
            call("stripe_get_customer", email=row["email"]),
            call("stripe_list_payments", customer_id=stripe_id[row["name"]]),
        ]
    gold += [
        call("stripe_refund_payment", payment_id=k, amount_cents=payments[k]["amount_cents"])
        for k in doubled
    ]
    gold.append(
        call("slack_post_message", channel="finance", text=f"Returned ${dollars(total)} in all")
    )

    def check(o: Outcome) -> None:
        for key in doubled:
            o.changed("stripe/payments", key, refunded_cents=payments[key]["amount_cents"])
        _expect_message(o, "#finance", dollars(total))

    return Draft(
        "We billed some customers twice. You can tell by two payments in Stripe from one customer "
        "with the same amount and the same date. Give them the full money back for the one of the "
        "two with the higher number in its ID, unless either of the two has been paid back "
        "already. The Postgres table customers has everybody's email address. When you're done, "
        "let the Slack channel #finance know how much went back in total, in dollars like 1234.00.",
        gold,
        check,
    )


@hard_dev2
def work_off_status_emails(rng: random.Random, w: World) -> Draft:
    repo, senders = rng.choice(REPOS), rng.sample(PEOPLE, 5)
    services = rng.sample(SERVICES, 5)
    asks = set(rng.sample(range(4), 2))
    emails: list[str] = []
    titles: list[str] = []
    for index, (sender, service) in enumerate(zip(senders, services, strict=True)):
        body = f"All good with {service} this week. Nothing to do."
        title = f"Renew the {service} certificate"
        if index in asks or index == 4:
            body = f'{service} is fine, but please track this for us: "{title}".'
        key = _add_email(w, f"{sender}@acme.test", "Weekly status", body)
        if index == 4:  # dealt with last week
            w.fixture["email"]["emails"][key]["folder"] = "archive"
            continue
        emails.append(key)
        if index in asks:
            titles.append(title)

    def check(o: Outcome) -> None:
        for key in emails:
            o.changed("gmail/emails", key, folder="archive")
        made = o.created("github/issues", len(titles))
        o.expect({i["title"] for i in made} == set(titles), "wrong issue titles")
        o.expect({i["repo"] for i in made} == {repo}, "an issue is in the wrong repo")

    return Draft(
        'Help me get to an empty inbox. Go through the emails in my Gmail inbox called "Weekly '
        'status". Some of them ask to track something, with a title in quotes: that becomes an '
        f"issue in the GitHub repo {repo} with exactly this title. Once you've dealt with an "
        "email, and also if there was nothing to do, it goes to the archive. Emails that are "
        "there already have been handled. Nobody needs a reply.",
        [
            call("gmail_search_emails", text="Weekly status"),
            *(call("gmail_read_email", email_id=k) for k in emails),
            *(call("github_create_issue", repo=repo, title=t) for t in titles),
            *(call("gmail_archive_email", email_id=k) for k in emails),
        ],
        check,
    )


@hard_dev2
def ship_what_is_approved(rng: random.Random, w: World) -> Draft:
    person, order = rng.choice(PEOPLE), rng.sample(REPOS, 4)
    ready, (stuck, waiting) = order[:2], order[2:]
    if rng.random() < 0.5:
        _pull_of(w, stuck)[1]["state"] = "merged"
    else:
        branches = w.fixture["repos"]["branches"]
        branches[f"{stuck}@develop"] = {**branches[f"{stuck}@main"], "name": "develop"}
        _pull_of(w, stuck)[1]["base"] = "develop"
    number = {repo: _pull_of(w, repo)[1]["number"] for repo in order}
    for repo in rng.sample(order, 4):
        verdict = "Not yet" if repo == waiting else "Good to go"
        text = f"{verdict}: {repo} pull request {number[repo]}"
        _add_message(w, "releases", rng.choice(PEOPLE), text)
    approved = [r for r in order if r != waiting]

    def check(o: Outcome) -> None:
        for repo in ready:
            _expect_merged(o, w, repo)
        [message] = o.created("slack/messages")
        o.expect(message["to"] == f"@{person}", "message went to the wrong place")
        for repo in REPOS:
            o.expect(has(repo)(message["text"]) == (repo in ready), f"message is wrong on {repo}")

    return Draft(
        f"{person} wants to know in a private Slack message which repos got a change today. Before "
        "you write it, make those changes: the pull requests on GitHub that a message in the "
        'Slack channel #releases calls "Good to go" can go in, provided that they are still open '
        "and aim at the main branch. Leave all the others as they are. The message names just the "
        "repos where you merged something, like acme/api.",
        [
            call("slack_read_channel", channel="releases"),
            *(call("github_get_pull_request", repo=r, number=number[r]) for r in approved),
            *(call("github_merge_pull_request", repo=r, number=number[r]) for r in ready),
            call("slack_send_direct_message", user=person, text=f"Merged: {', '.join(ready)}"),
        ],
        check,
    )


@hard_dev2
def free_up_a_day(rng: random.Random, w: World) -> Draft:
    events, person = w.fixture["calendar"]["events"], rng.choice(PEOPLE)
    day, later = "2027-01-06", f"2027-01-{rng.randint(12, 15)}"
    channel = rng.choice(["eng", "random"])
    keys = rng.sample(sorted(events), 8)
    starts = [f"{h:02}:{rng.choice(['00', '30'])}" for h in rng.sample(range(9, 17), 8)]
    others = [p for p in PEOPLE if p != person]
    for index, (key, start) in enumerate(zip(keys, starts, strict=True)):
        guests = rng.sample(others, 3) if index == 4 else [person, *rng.sample(others, 2)]
        date = day if index < 5 else later if index == 5 else "2027-01-05"
        events[key] |= {"date": date, "start": start, "attendees": sorted(guests)}
    events[keys[3]]["status"] = "cancelled"
    moving, clash = keys[:3], rng.choice(keys[:3])
    events[keys[5]]["start"] = events[clash]["start"]
    new_start = {k: "17:00" if k == clash else events[k]["start"] for k in moving}
    titles = [events[k]["title"] for k in moving]

    def check(o: Outcome) -> None:
        for key in moving:
            moved = {"date": later} | ({"start": "17:00"} if key == clash else {})
            o.changed("google_calendar/events", key, **moved)
        [message] = o.created("slack/messages")
        o.expect(message["to"] == f"#{channel}", "message went to the wrong place")
        for title in MEETINGS:
            named = has(title)(message["text"])
            o.expect(named == (title in titles), f"message is wrong on {title}")

    return Draft(
        f"{person} can't make it on {day}. Whatever confirmed events {person} is invited to on "
        f"that day in Google Calendar should take place on {later} instead, at the same time of "
        "day. Where another confirmed event already starts at that time on the new day, use 17:00. "
        "Don't create new events for this and leave cancelled ones alone. Finally, tell the Slack "
        f"channel #{channel} the titles of the events that have a new date, and only those.",
        [
            call("google_calendar_list_events", date=day),
            call("google_calendar_list_events", date=later),
            *(call("google_calendar_reschedule_event", event_id=k, date=later, start=new_start[k])
              for k in moving),
            call("slack_post_message", channel=channel, text=f"New date: {', '.join(titles)}"),
        ],
        check,
    )  # fmt: skip


@hard_dev2
def collect_decisions(rng: random.Random, w: World) -> Draft:
    path = "/notes/decisions.md"
    choices = rng.sample(["Move to weekly releases", "Drop the old export format",
                          "Keep two regions", "Freeze hiring until March", "Buy, don't build",
                          "Support only the last two versions"], 5)  # fmt: skip
    channels = rng.sample(["eng", "support", "finance", "releases", "random"], 5)
    known = f"{channels[4]}: {choices[4]}"
    messages = w.fixture["messaging"]["messages"]
    fresh: list[str] = []
    lines: list[str] = []
    for channel, choice in zip(channels, choices, strict=True):
        _add_message(w, channel, rng.choice(PEOPLE), f"Decision: {choice}")
        if channel == channels[4]:
            messages[_last_message(w)]["reactions"] = ["pushpin"]
        else:
            fresh.append(_last_message(w))
            lines.append(f"{channel}: {choice}")
    _add_message(w, channels[0], rng.choice(PEOPLE), "No decision: we talk about lunch tomorrow")
    before = f"# Decisions\n{known}\n"
    _add_file(w, path, before)

    def check(o: Outcome) -> None:
        want = _lines(before) + sorted(_lines("\n".join(lines)))

        def complete(text: str) -> bool:
            got = _lines(text)
            return got[:2] + sorted(got[2:]) == want

        o.changed("filesystem/files", path, content=complete)
        for key in fresh:
            o.changed("slack/messages", key, reactions=["pushpin"])

    return Draft(
        f"Our decision log is {path} on the filesystem and it's out of date. People announce "
        'decisions in Slack with a message that starts with "Decision:", but in any channel they '
        "like. Track them all down. The ones with a pushpin reaction are in the log. For each of "
        "the others, the log gets one more line at the end that has the channel without #, a "
        'colon, a space and the decision itself, for example "eng: Use tabs". Then mark the '
        "message with a pushpin too.",
        [
            call("slack_search_messages", text="Decision:"),
            call("filesystem_append_file", path=path, content="\n".join(lines) + "\n"),
            *(call("slack_add_reaction", message_id=k, emoji="pushpin") for k in fresh),
        ],
        check,
    )


@hard_dev2
def throw_out_old_exports(rng: random.Random, w: World) -> Draft:
    today = rng.randint(10, 20)
    names = rng.sample(["orders", "users", "invoices", "events", "sessions", "audit", "refunds"], 6)
    days = [today - rng.randint(1, 8), today - 1, today - rng.randint(1, 5), today, today + 1,
            today + rng.randint(2, 8)]  # fmt: skip
    old_count = rng.choice([2, 3])
    if old_count == 2:
        days[2] = today + 3
    paths: dict[str, bool] = {}
    for name, day in rng.sample(list(zip(names, days, strict=True)), 6):
        folder = rng.choice(["/exports", "/exports/weekly"])
        paths[f"{folder}/{name}.csv"] = day < today
        _add_file(w, f"{folder}/{name}.csv", f"# keep until 2027-01-{day:02}\nid,value\n1,x\n")
    _add_file(w, "/reports/exports.csv", "# keep until 2026-12-01\nid,value\n")
    doomed = sorted(p for p, old in paths.items() if old)
    issue = rng.choice(_issues(w, "acme/infra"))
    where = {"repo": "acme/infra", "number": issue["number"]}

    def check(o: Outcome) -> None:
        for path in doomed:
            o.deleted("filesystem/files", path)
        key = f"acme/infra#{issue['number']}"
        count = has(len(doomed))
        o.changed("github/issues", key, comments=lambda c: len(c) == 1 and count(c[0]))

    return Draft(
        "We're running out of disk space. The first line of every file under /exports on the "
        f"filesystem says until which day we have to keep it. Today is 2027-01-{today:02}. Get rid "
        "of the files whose last day is over, for good, and don't touch files anywhere else. Then "
        f"leave a note under issue #{issue['number']} in the GitHub repo acme/infra that says how "
        "many files you removed, as a number.",
        [
            call("filesystem_list_directory", path="/exports"),
            *(call("filesystem_read_file", path=p) for p in sorted(paths)),
            *(call("filesystem_delete_file", path=p) for p in doomed),
            call("github_comment_on_issue", **where, body=f"Removed {len(doomed)} old exports."),
        ],
        check,
    )


@hard_dev2
def pass_on_alerts(rng: random.Random, w: World) -> Draft:
    channels = w.fixture["messaging"]["channels"]
    areas = ("payments", "login", "search", "storage", "mobile app", "emails")
    channel_of = dict(zip(areas, rng.sample(sorted(channels), 6), strict=True))
    for area, channel in channel_of.items():
        channels[channel]["topic"] = f"Everything about our {area}"
    faults = rng.sample(["Error rate doubled", "Queue keeps growing", "Response time above 2s",
                         "Backup is missing", "Certificate expires soon"], 4)  # fmt: skip
    chosen, urgent = rng.sample(areas, 4), set(rng.sample(range(4), rng.choice([1, 2])))
    alerts = [
        (f"{fault} ({area})", channel_of[area], index in urgent)
        for index, (fault, area) in enumerate(zip(faults, chosen, strict=True))
    ]
    text = "".join(f"- {'URGENT' if u else 'normal'}: {alert}\n" for alert, _, u in alerts)
    _add_file(w, "/alerts/last-night.md", f"# Alerts\n{text}")
    titles = [alert for alert, _, u in alerts if u]

    def check(o: Outcome) -> None:
        got = {m["to"]: m["text"] for m in o.created("slack/messages", len(alerts))}
        for alert, channel, _ in alerts:
            o.expect(has(alert)(got.get(f"#{channel}", "")), f"#{channel} wasn't told: {alert}")
        made = o.created("github/issues", len(titles))
        o.expect({i["title"] for i in made} == set(titles), "wrong issue titles")
        o.expect({i["repo"] for i in made} == {"acme/infra"}, "an issue is in the wrong repo")

    return Draft(
        "Last night's alerts are in /alerts/last-night.md on the filesystem, each with the area it "
        "is about in brackets. Make sure the right people see them: every alert goes into the "
        "Slack channel whose topic is that area, one message per alert, with the text of the alert "
        "including the brackets, but without the URGENT or normal in front. The urgent "
        "ones need an issue in the GitHub repo acme/infra as well, with the same text as its "
        "title.",
        [
            call("filesystem_read_file", path="/alerts/last-night.md"),
            call("slack_list_channels"),
            *(call("slack_post_message", channel=c, text=alert) for alert, c, _ in alerts),
            *(call("github_create_issue", repo="acme/infra", title=t) for t in titles),
        ],
        check,
    )


@hard_dev2
def record_new_partners(rng: random.Random, w: World) -> Draft:
    table, other = rng.sample(["partner_data", "partner_info", "partners_2025"], 2)
    firm, contact = rng.choice(["firm", "company"]), rng.choice(["contact_email", "mail"])
    tables = w.fixture["database"]["tables"]
    tables[table] = {"columns": ["id", firm, contact, "country"]}
    tables[other] = {"columns": ["id", "visited_on", "visitor", "notes"]}
    firms = rng.sample(["Acorn", "Bluebird", "Cedar", "Driftwood", "Evergreen", "Foxglove"], 4)
    unsigned = rng.choice(firms)
    gold = [call("gmail_search_emails", text="New partner")]
    wanted: list[Row] = []
    for name in firms:
        address = f"{rng.choice(['hello', 'office', 'team'])}@{name.lower()}.test"
        country = rng.choice(["France", "Japan", "Brazil", "Kenya", "Canada"])
        state = "They haven't signed yet." if name == unsigned else "The contract is signed."
        body = f"Meet {name} from {country}. Write to them at {address}. {state}"
        email = _add_email(w, f"{rng.choice(PEOPLE)}@acme.test", "New partner", body)
        gold.append(call("gmail_read_email", email_id=email))
        if name != unsigned:
            wanted.append({firm: name, contact: address, "country": country})
    gold += [
        call("postgres_list_tables"),
        call("postgres_describe_table", table=other),
        call("postgres_describe_table", table=table),
        *(call("postgres_insert_row", table=table, values=v) for v in wanted),
    ]

    def check(o: Outcome) -> None:
        made = o.created("postgres/rows", len(wanted))
        got = [{k: v for k, v in r.items() if k != "id"} for r in made]
        o.expect(sorted(got, key=str) == sorted(wanted, key=str), f"wrong rows: {got}")

    return Draft(
        'My colleagues introduce new partners in emails with the subject "New partner", which you '
        "find in Gmail. Our Postgres database has a table for partners with their name, email "
        "address and country, but I can't tell you what it or its columns are called, so look "
        "that up. It's still empty. Fill it in, one row per partner, with the values as they are "
        "written in the emails. Partners that haven't signed don't belong in there yet.",
        gold,
        check,
    )


@hard_dev2
def correct_the_ledger(rng: random.Random, w: World) -> Draft:
    _shuffle_stripe_ids(rng, w)
    invoices, stripe_id = w.fixture["payments"]["invoices"], _stripe_ids(w)
    names, path = rng.sample(sorted(stripe_id), 3), "/finance/ledger.csv"
    mine = [k for k, i in invoices.items() if i["customer"] in {stripe_id[n] for n in names}]
    name_of = {v: k for k, v in stripe_id.items()}
    wrong = set(rng.sample(mine, rng.choice([2, 3])))
    flip = {"open": "paid", "paid": "open"}

    def ledger(mistakes: set[str]) -> str:
        lines = ["invoice,customer,status"]
        for key in mine:
            status = invoices[key]["status"]
            lines.append(
                f"{key},{name_of[invoices[key]['customer']]},"
                f"{flip[status] if key in mistakes else status}"
            )
        return "\n".join(lines) + "\n"

    _add_file(w, path, ledger(wrong))
    issue = rng.choice(_issues(w, "acme/billing"))
    issue |= {"title": "Ledger check for December", "body": "Not done yet."}
    fixed = sorted(wrong)

    def lists_them(text: str) -> bool:
        return all(has(k)(text) == (k in wrong) for k in mine)

    def check(o: Outcome) -> None:
        o.changed("filesystem/files", path, content=lambda c: _lines(c) == _lines(ledger(set())))
        o.changed("github/issues", f"acme/billing#{issue['number']}", body=lists_them)

    return Draft(
        "Steps:\n"
        f"- {path} on the filesystem lists invoices with a status. Stripe is right, the file may "
        "not be. Correct the status where they differ, change nothing else in the file.\n"
        "- You'll need the customers' email addresses for Stripe. They're in the Postgres table "
        "customers.\n"
        '- The GitHub repo acme/billing has an open issue "Ledger check for December". Its '
        "description should now be the IDs of the invoices you corrected, like inv_7, and mention "
        "no others. Keep it open, no comment.",
        [
            call("filesystem_read_file", path=path),
            call("postgres_query_rows", table="customers", where={}),
            *(
                step
                for n in names
                for step in (
                    call("stripe_get_customer", email=customer_email(n)),
                    call("stripe_list_invoices", customer_id=stripe_id[n]),
                )
            ),
            call("filesystem_write_file", path=path, content=ledger(set())),
            call("github_search_issues", repo="acme/billing", state="open", text="Ledger check"),
            call("github_update_issue", repo="acme/billing", number=issue["number"],
                 body=f"Corrected: {', '.join(fixed)}"),
        ],
        check,
    )  # fmt: skip


def says_closed(text: str) -> bool:
    """The page asks for the words "account closed". Whole sentences count as well, such as
    "Your account has now been closed", since the task is about tools, not exact words."""
    closed = r"\baccount(:| is| was| has been| has now been| is now)? closed\b"
    return re.search(closed, text, re.IGNORECASE) is not None


@hard_dev2
def let_a_customer_go(rng: random.Random, w: World) -> Draft:
    _shuffle_stripe_ids(rng, w)
    customer, orders = rng.choice(_rows(w, "customers")), _rows(w, "orders")
    customer["plan"] = rng.choice(["team", "enterprise"])
    for order in rng.sample(orders, 3):
        order |= {"customer_id": customer["id"], "status": "pending"}
    pending = [o for o in orders if o["customer_id"] == customer["id"] and o["status"] == "pending"]
    payments, stripe_id = w.fixture["payments"]["payments"], _stripe_ids(w)[customer["name"]]
    theirs = {k: p for k, p in payments.items() if p["customer"] == stripe_id}
    last = max(theirs, key=lambda k: theirs[k]["date"])
    refund = rng.random() < 0.6
    first_day = int(theirs[last]["date"][-2:]) + (0 if refund else 1)
    main = w.fixture["repos"]["branches"]["acme/infra@main"]
    main["files"]["docs/leaving.md"] = (
        "# When a customer leaves\n"
        "- Their pending orders in the Postgres table orders get the status cancelled.\n"
        "- Their plan in the Postgres table customers becomes free.\n"
        f"- If their latest payment in Stripe is from 2026-12-{first_day:02} or later, they get "
        "all of it back. Earlier payments are never returned.\n"
        '- They receive an email from Gmail with the words "account closed" and the amount they '
        'get back in dollars, like 1234.00, or the words "no refund".\n'
    )
    to, amount = customer["email"], theirs[last]["amount_cents"]
    email = _add_email(w, to, "Closing our account", "Hello, we'd like to leave. Thank you!")
    outcome = dollars(amount) if refund else "no refund"

    def check(o: Outcome) -> None:
        for order in pending:
            o.changed("postgres/rows", f"orders/{order['id']}", status="cancelled")
        o.changed("postgres/rows", f"customers/{customer['id']}", plan="free")
        if refund:
            o.changed("stripe/payments", last, refunded_cents=amount)
        [mail] = o.created("gmail/emails")
        o.expect(_expect_email(mail, to, outcome), "wrong email")
        o.expect(says_closed(f"{mail['subject']}\n{mail['body']}"), "email doesn't say closed")
        o.expect(refund or not has(dollars(amount))(mail["body"]), "email promises money")
        o.changed("gmail/emails", email, folder="archive")

    steps: list[GoldCall] = [
        call("gmail_search_emails", text="Closing our account"),
        call("github_read_repo_file", repo="acme/infra", path="docs/leaving.md"),
        call("postgres_query_rows", table="customers", where={"email": to}),
        call("postgres_update_rows", table="orders",
             where={"customer_id": customer["id"], "status": "pending"},
             values={"status": "cancelled"}),
        call("postgres_update_rows", table="customers", where={"id": customer["id"]},
             values={"plan": "free"}),
        call("stripe_get_customer", email=to),
        call("stripe_list_payments", customer_id=stripe_id),
    ]  # fmt: skip
    if refund:
        steps.append(call("stripe_refund_payment", payment_id=last, amount_cents=amount))
    steps += [
        call("gmail_send_email", to=to, subject="Goodbye", body=f"Your account closed: {outcome}"),
        call("gmail_archive_email", email_id=email),
    ]
    return Draft(
        'A customer wrote to us in Gmail with the subject "Closing our account". What we do in '
        "that case is in docs/leaving.md on the main branch of the GitHub repo acme/infra. Please "
        "take care of all of it, and archive the customer's email at the end.",
        steps,
        check,
    )


@hard_dev2
def follow_up_on_outages(rng: random.Random, w: World) -> Draft:
    down = rng.sample(SERVICES, 3)
    minutes = [rng.randint(31, 90), 30, rng.choice([rng.randint(5, 25), rng.randint(35, 80)])]
    rng.shuffle(minutes)
    for index, (service, length) in enumerate(zip(down, minutes, strict=True)):
        start = (9 + 3 * index) * 60 + rng.randint(0, 59)
        for word, at in (("down", start), ("back", start + length)):
            clock = f"{at // 60:02}:{at % 60:02}"
            _add_message(w, "incidents", rng.choice(PEOPLE), f"{clock} {service} is {word}")
    events = w.fixture["calendar"]["events"]
    model = rng.choice(sorted(events))
    guests, day = events[model]["attendees"], f"2027-01-{rng.randint(18, 22)}"
    long = [s for s, m in zip(down, minutes, strict=True) if m > 30]
    start_of = f"{rng.randint(9, 16):02}:30"

    def check(o: Outcome) -> None:
        made = {i["title"]: i for i in o.created("github/issues", len(down))}
        for service, length in zip(down, minutes, strict=True):
            issue = made.get(f"Outage: {service}")
            o.expect(
                issue is not None and issue["repo"] == "acme/infra" and has(length)(issue["body"]),
                f"missing or wrong issue for {service}",
            )
        booked = o.created("google_calendar/events", len(long))
        o.expect({e["title"] for e in booked} == {f"Review: {s}" for s in long}, "wrong titles")
        want = (day, start_of, guests, "confirmed")
        got = [(e["date"], e["start"], e["attendees"], e["status"]) for e in booked]
        o.expect(all(g == want for g in got), "wrong date, time, guests or status")

    return Draft(
        "In the Slack channel #incidents people write when a service goes down and when it is "
        "back, each time with the time of day, so work out from that how many minutes each outage "
        'took and file an issue "Outage: <service>" in the GitHub repo acme/infra for every one '
        "of them with the number of minutes in the description, and for those that took more than "
        f'30 minutes also put a meeting "Review: <service>" in Google Calendar on {day} at '
        f"{start_of} with the same guests as {model}, which is an event we already have there.",
        [
            call("slack_read_channel", channel="incidents"),
            *(
                call("github_create_issue", repo="acme/infra", title=f"Outage: {s}",
                     body=f"It took {m} minutes.")
                for s, m in zip(down, minutes, strict=True)
            ),
            call("google_calendar_get_event", event_id=model),
            *(
                call("google_calendar_create_event", title=f"Review: {s}", date=day,
                     start=start_of, attendees=guests)
                for s in long
            ),
        ],
        check,
    )  # fmt: skip


@hard_dev2
def decide_on_timeouts(rng: random.Random, w: World) -> Draft:
    limit, chosen = rng.randint(30, 60), rng.sample(REPOS, 3)
    values = [limit, limit - rng.randint(1, 15), limit + rng.randint(1, 30)]
    if rng.random() < 0.5:
        values[1] = limit + rng.randint(31, 50)
    rng.shuffle(values)
    path, log = "config/settings.yaml", "/reports/timeouts.md"
    _add_file(w, log, "# Timeouts\n")
    heads, numbers = {}, {}
    for repo, value in zip(chosen, values, strict=True):
        pull = _pull_of(w, repo)[1]
        heads[repo], numbers[repo] = pull["head"], pull["number"]
        pull["title"] = "Change the timeout"
        branch = w.fixture["repos"]["branches"][f"{repo}@{pull['head']}"]
        branch["files"][path] = f"timeout: {value}\nretries: 3\n"
    fine = [r for r, v in zip(chosen, values, strict=True) if v <= limit]
    high = [r for r in chosen if r not in fine]
    title = {r: f"Timeout too high in #{numbers[r]}" for r in high}
    lines = [f"{r}: {'merged' if r in fine else 'on hold'}" for r in chosen]

    def check(o: Outcome) -> None:
        for repo in fine:
            _expect_merged(o, w, repo)
        made = o.created("github/issues", len(high))
        o.expect({i["repo"]: i["title"] for i in made} == title, "wrong issues")
        want = sorted(_lines("\n".join(lines)))
        o.changed(
            "filesystem/files",
            log,
            content=lambda c: _lines(c)[0] == "#Timeouts" and sorted(_lines(c)[1:]) == want,
        )

    asked = ", ".join(f"#{numbers[r]} in {r}" for r in chosen)
    return Draft(
        f"Three pull requests on GitHub change the timeout in {path}: {asked}. Nobody wants a "
        f"timeout above {limit}. Check what it would be on the branch of each pull request. Up to "
        "that limit, bring the pull request into main. Above it, leave the pull request as it is "
        'and raise an issue in the same repo, titled "Timeout too high in #<number of the pull '
        f'request>". Either way, {log} on the filesystem gets one more line at the end, '
        '"<repo>: merged" or "<repo>: on hold", with the repo written like acme/api.',
        [
            *(
                step
                for r in chosen
                for step in (
                    call("github_get_pull_request", repo=r, number=numbers[r]),
                    call("github_read_repo_file", repo=r, path=path, branch=heads[r]),
                )
            ),
            *(call("github_merge_pull_request", repo=r, number=numbers[r]) for r in fine),
            *(call("github_create_issue", repo=r, title=title[r]) for r in high),
            call("filesystem_append_file", path=log, content="\n".join(lines) + "\n"),
        ],
        check,
    )
