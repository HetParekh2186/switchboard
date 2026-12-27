"""Calendar events."""

from __future__ import annotations

from typing import Annotated, Any

from toolstorm.tools.spec import FreeText, ToolClass, operation
from toolstorm.world import Tables, next_id, require

EventId = Annotated[str, "Event ID, e.g. evt_3."]
Date = Annotated[str, "Date as YYYY-MM-DD."]
Time = Annotated[str, "Start time as HH:MM, 24-hour."]


@operation("calendar", ToolClass.READ_ONLY)
def list_events(
    s: Tables, date: Annotated[str | None, "Only events on this date, YYYY-MM-DD."] = None
) -> dict[str, Any]:
    """List calendar events, optionally for one date."""
    rows = [{"id": k, **e} for k, e in s["events"].items() if date is None or e["date"] == date]
    return {"events": rows}


@operation("calendar", ToolClass.READ_ONLY)
def get_event(s: Tables, event_id: EventId) -> dict[str, Any]:
    """Get one event with its attendees."""
    return {"id": event_id, **require(s["events"], event_id, "Event")}


@operation("calendar", ToolClass.CHECKABLE)
def create_event(
    s: Tables,
    title: Annotated[str, "Event title.", FreeText()],
    date: Date,
    start: Time,
    attendees: Annotated[list[str] | None, "Usernames to invite."] = None,
) -> dict[str, Any]:
    """Create an event and invite people."""
    key = next_id(s["events"], "evt")
    s["events"][key] = {
        "title": title,
        "date": date,
        "start": start,
        "attendees": sorted(set(attendees or [])),
        "status": "confirmed",
    }
    return {"event_id": key}


@operation("calendar", ToolClass.IDEMPOTENT)
def reschedule_event(s: Tables, event_id: EventId, date: Date, start: Time) -> dict[str, Any]:
    """Move an existing event to another date and time."""
    require(s["events"], event_id, "Event").update(date=date, start=start)
    return {"event_id": event_id, "date": date, "start": start}


@operation("calendar", ToolClass.IDEMPOTENT)
def cancel_event(s: Tables, event_id: EventId) -> dict[str, Any]:
    """Cancel an event. It stays on the calendar with status cancelled."""
    require(s["events"], event_id, "Event")["status"] = "cancelled"
    return {"event_id": event_id, "status": "cancelled"}
