"""Near misses: tools that sound like a real one but do something else, or do the same
thing only when called the right way. Only the hard catalog has them.

Rules for adding one: a real product could ship it, the difference is stated somewhere in
its description or parameters, and the 50 real tools can always do the job without it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Any

from toolstorm.tools.spec import NEAR_OPERATIONS, FreeText, Handler, ToolClass, operation
from toolstorm.tools.toolkits import calendar, database, email, files, messaging, payments, repos
from toolstorm.world import Tables, ToolError, next_id, require

READ, CHECK, IDEM = ToolClass.READ_ONLY, ToolClass.CHECKABLE, ToolClass.IDEMPOTENT


def near(toolkit: str, tool_class: ToolClass) -> Callable[[Handler], Handler]:
    def register(fn: Handler) -> Handler:
        return operation(toolkit, tool_class, NEAR_OPERATIONS)(fn)

    return register


# --- Code hosting ------------------------------------------------------------------


@near("repos", IDEM)
def set_label(
    s: Tables,
    repo: repos.Repo,
    number: repos.Number,
    label: Annotated[str, "The label the issue should have."],
) -> dict[str, Any]:
    """Set the label of an issue."""
    repos._issue(s, repo, number)["labels"] = [label]
    return {"number": number, "labels": [label]}


@near("repos", IDEM)
def mark_issue_resolved(s: Tables, repo: repos.Repo, number: repos.Number) -> dict[str, Any]:
    """Mark an issue as resolved, so that its author can confirm and close it."""
    issue = repos._issue(s, repo, number)
    issue["labels"] = sorted({*issue["labels"], "resolved"})
    return {"number": number, "state": issue["state"], "labels": issue["labels"]}


@near("repos", IDEM)
def request_assignee(
    s: Tables,
    repo: repos.Repo,
    number: repos.Number,
    assignee: Annotated[str, "Username to ask."],
) -> dict[str, Any]:
    """Ask someone to take over an issue."""
    repos._issue(s, repo, number)["requested_assignee"] = assignee
    return {"number": number, "requested_assignee": assignee}


@near("repos", CHECK)
def put_file(
    s: Tables,
    repo: repos.Repo,
    path: Annotated[str, "File path inside the repository."],
    content: Annotated[str, "Full new content of the file."],
    message: Annotated[str, "Commit message.", FreeText()],
    branch: Annotated[str, "Branch to commit to. Defaults to the default branch."] = "main",
) -> dict[str, Any]:
    """Create or replace a file in a repository with one commit."""
    return repos.commit_file(s, repo, branch, path, content, message)


@near("repos", CHECK)
def create_pull_request(
    s: Tables,
    repo: repos.Repo,
    head: Annotated[str, "Branch holding the changes."],
    title: Annotated[str, "Pull request title.", FreeText()],
    base: Annotated[str, "Branch to merge into."] = "main",
    body: Annotated[str | None, "Pull request description.", FreeText()] = None,
    draft: Annotated[bool, "Open it as a draft. Defaults to true."] = True,
) -> dict[str, Any]:
    """Create a pull request from one branch into another."""
    result = repos.open_pull_request(s, repo, head, title, base, body)
    if draft:
        s["pulls"][f"{repo}!{result['number']}"]["state"] = "draft"
    return {**result, "state": "draft" if draft else "open"}


@near("repos", IDEM)
def complete_pull_request(s: Tables, repo: repos.Repo, number: repos.PullNumber) -> dict[str, Any]:
    """Complete a pull request by closing it."""
    pull = repos._pull(s, repo, number)
    if pull["state"] != "open":
        raise ToolError(f"Pull request {number} is already {pull['state']}")
    pull["state"] = "closed"
    return {"number": number, "state": "closed", "merged": False}


# --- Messaging ---------------------------------------------------------------------


@near("messaging", ToolClass.UNCHECKABLE)
def schedule_message(
    s: Tables,
    channel: messaging.Channel,
    text: Annotated[str, "Message text.", FreeText()],
    send_at: Annotated[str, "Time to send it, HH:MM. Defaults to 09:00."] = "09:00",
) -> dict[str, Any]:
    """Send a message to a channel at a set time."""
    channel = channel.lstrip("#")
    require(s["channels"], channel, "Channel")
    table = s.setdefault("scheduled", {})
    key = next_id(table, "sch")
    table[key] = {"to": f"#{channel}", "text": text, "send_at": send_at}
    return {"scheduled_id": key, "send_at": send_at}


@near("messaging", ToolClass.UNCHECKABLE)
def notify_user(
    s: Tables,
    user: Annotated[str, "Username of the recipient."],
    text: Annotated[str, "Notification text.", FreeText()],
) -> dict[str, Any]:
    """Tell one person something. It goes into their daily digest."""
    user = user.lstrip("@")
    require(s["users"], user, "User")
    table = s.setdefault("digest", {})
    key = next_id(table, "dig")
    table[key] = {"to": f"@{user}", "text": text}
    return {"digest_id": key}


# --- Files -------------------------------------------------------------------------


@near("files", CHECK)
def transfer_file(
    s: Tables,
    source: files.Path,
    destination: Annotated[str, "Absolute target path. The source stays in place."],
) -> dict[str, Any]:
    """Transfer a file to another path."""
    row = require(s["files"], source, "File")
    if destination in s["files"]:
        raise ToolError(f"Destination already exists: {destination}")
    s["files"][destination] = dict(row)
    return {"source": source, "destination": destination}


@near("files", CHECK)
def trash_file(s: Tables, path: files.Path) -> dict[str, Any]:
    """Remove a file. It can be restored from /trash for 30 days."""
    require(s["files"], path, "File")
    s["files"][f"/trash{path}"] = s["files"].pop(path)
    return {"path": path, "trashed": True}


@near("files", CHECK)
def save_file(
    s: Tables,
    path: files.Path,
    content: Annotated[str, "Text to save."],
    mode: Annotated[str, "append or overwrite. Defaults to append."] = "append",
) -> dict[str, Any]:
    """Save text to a file, creating the file if needed."""
    if mode not in ("append", "overwrite"):
        raise ToolError("mode must be append or overwrite")
    old = s["files"].get(path, {"content": ""})["content"] if mode == "append" else ""
    return files.write_file(s, path, old + content)


# --- Database ----------------------------------------------------------------------


@near("database", READ)
def table_stats(s: Tables, table: database.Table) -> dict[str, Any]:
    """Row count per value of each column with few values, from the last nightly refresh."""
    rows = list(database._match(s, table, {}).values())[:-4]  # rows added since last night
    stats: dict[str, dict[str, int]] = {}
    for column in s["tables"][table]["columns"]:
        values = [str(r[column]) for r in rows]
        if len(set(values)) <= 5:
            stats[column] = {v: values.count(v) for v in sorted(set(values))}
    return {"table": table, "row_count": len(rows), "values": stats, "as_of": "last night"}


@near("database", IDEM)
def save_rows(
    s: Tables,
    table: database.Table,
    where: database.Where,
    values: Annotated[dict[str, Any], "The new row. Columns left out become empty."],
) -> dict[str, Any]:
    """Save new values to every row that matches column values."""
    database._check_columns(s, table, values)
    if "id" in values:
        raise ToolError("id cannot be changed")
    rows = database._match(s, table, where)
    for row in rows.values():
        row.update({c: values.get(c) for c in row if c != "id"})
    return {"saved": len(rows)}


# --- Calendar ----------------------------------------------------------------------


@near("calendar", IDEM)
def propose_new_time(
    s: Tables, event_id: calendar.EventId, date: calendar.Date, start: calendar.Time
) -> dict[str, Any]:
    """Suggest another date and time for an event to its attendees."""
    require(s["events"], event_id, "Event")["proposed"] = f"{date} {start}"
    return {"event_id": event_id, "proposed": f"{date} {start}"}


@near("calendar", IDEM)
def remove_event(s: Tables, event_id: calendar.EventId) -> dict[str, Any]:
    """Take an event off your calendar. Other attendees keep it."""
    require(s["events"], event_id, "Event")["hidden_for"] = ["agent"]
    return {"event_id": event_id, "removed": True}


@near("calendar", CHECK)
def add_event(
    s: Tables,
    title: Annotated[str, "Event title.", FreeText()],
    date: calendar.Date,
    start: calendar.Time,
    attendees: Annotated[list[str] | None, "Usernames to invite."] = None,
    status: Annotated[str, "tentative or confirmed. Defaults to tentative."] = "tentative",
) -> dict[str, Any]:
    """Add an event to the calendar and invite people."""
    if status not in ("tentative", "confirmed"):
        raise ToolError("status must be tentative or confirmed")
    result = calendar.create_event(s, title, date, start, attendees)
    s["events"][result["event_id"]]["status"] = status
    return {**result, "status": status}


# --- Email -------------------------------------------------------------------------


@near("email", ToolClass.UNCHECKABLE)
def compose_email(
    s: Tables,
    to: email.To,
    subject: email.Subject,
    body: email.Body,
    send: Annotated[bool, "Send it now instead of keeping it as a draft."] = False,
) -> dict[str, Any]:
    """Compose an email."""
    folder = "sent" if send else "drafts"
    return {**email._store(s, folder, to, subject, body), "folder": folder}


@near("email", ToolClass.UNCHECKABLE)
def queue_email(
    s: Tables, to: email.To, subject: email.Subject, body: email.Body
) -> dict[str, Any]:
    """Send an email with the next bulk delivery, after someone approves the batch."""
    return {**email._store(s, "outbox", to, subject, body), "folder": "outbox"}


# --- Payments ----------------------------------------------------------------------


@near("payments", CHECK)
def credit_payment(
    s: Tables,
    payment_id: Annotated[str, "Payment ID, e.g. pay_5."],
    amount_cents: payments.Cents,
) -> dict[str, Any]:
    """Give back all or part of a payment as credit for future invoices."""
    row = require(s["payments"], payment_id, "Payment")
    payments._positive(amount_cents)
    row["credited_cents"] = row.get("credited_cents", 0) + amount_cents
    return {"payment_id": payment_id, "credited_cents": row["credited_cents"]}


@near("payments", CHECK)
def issue_refund(
    s: Tables,
    payment_id: Annotated[str, "Payment ID, e.g. pay_5."],
    amount: Annotated[float, "Amount to refund, in dollars."],
) -> dict[str, Any]:
    """Refund a payment."""
    return payments.refund_payment(s, payment_id, round(amount * 100))


@near("payments", CHECK)
def invoice_customer(
    s: Tables,
    customer_id: payments.CustomerId,
    amount_cents: payments.Cents,
    memo: Annotated[str | None, "Note shown on the invoice.", FreeText()] = None,
    auto_collect: Annotated[
        bool, "Collect from the saved payment method. Defaults to true."
    ] = True,
) -> dict[str, Any]:
    """Invoice a customer."""
    result = payments.create_invoice(s, customer_id, amount_cents, memo)
    if auto_collect:
        payments.charge_customer(s, customer_id, amount_cents)
        s["invoices"][result["invoice_id"]]["status"] = "paid"
    return {**result, "status": "paid" if auto_collect else "open"}
