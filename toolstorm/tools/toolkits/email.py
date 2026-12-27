"""Email."""

from __future__ import annotations

from typing import Annotated, Any

from toolstorm.tools.spec import FreeText, ToolClass, operation
from toolstorm.world import Tables, next_id, require

EmailId = Annotated[str, "Email ID, e.g. em_3."]
To = Annotated[str, "Recipient address."]
Subject = Annotated[str, "Subject line.", FreeText()]
Body = Annotated[str, "Plain-text body.", FreeText()]


@operation("email", ToolClass.READ_ONLY)
def search_emails(
    s: Tables, text: Annotated[str, "Text in the sender or subject."]
) -> dict[str, Any]:
    """Search emails by sender or subject. Returns headers, not bodies."""
    needle = text.lower()
    rows = [
        {"id": k, **{f: m[f] for f in ("folder", "from", "to", "subject")}}
        for k, m in s["emails"].items()
        if needle in m["from"].lower() or needle in m["subject"].lower()
    ]
    return {"emails": rows}


@operation("email", ToolClass.READ_ONLY)
def read_email(s: Tables, email_id: EmailId) -> dict[str, Any]:
    """Read one email including its body."""
    return {"id": email_id, **require(s["emails"], email_id, "Email")}


def _store(s: Tables, folder: str, to: str, subject: str, body: str) -> dict[str, Any]:
    key = next_id(s["emails"], "em")
    s["emails"][key] = {
        "folder": folder,
        "from": "agent@acme.test",
        "to": to,
        "subject": subject,
        "body": body,
    }
    return {"email_id": key}


@operation("email", ToolClass.UNCHECKABLE)
def send_email(s: Tables, to: To, subject: Subject, body: Body) -> dict[str, Any]:
    """Send an email right away."""
    return _store(s, "sent", to, subject, body)


@operation("email", ToolClass.CHECKABLE)
def create_draft(s: Tables, to: To, subject: Subject, body: Body) -> dict[str, Any]:
    """Save an email as a draft without sending it."""
    return _store(s, "drafts", to, subject, body)


@operation("email", ToolClass.IDEMPOTENT)
def archive_email(s: Tables, email_id: EmailId) -> dict[str, Any]:
    """Move an email out of the inbox into the archive."""
    require(s["emails"], email_id, "Email")["folder"] = "archive"
    return {"email_id": email_id, "folder": "archive"}
