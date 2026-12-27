"""Team chat."""

from __future__ import annotations

from typing import Annotated, Any

from toolstorm.tools.spec import FreeText, ToolClass, operation
from toolstorm.world import Tables, next_id, require

Channel = Annotated[str, "Channel name without the leading #."]


@operation("messaging", ToolClass.READ_ONLY)
def list_channels(s: Tables) -> dict[str, Any]:
    """List all channels with their topics."""
    return {"channels": [dict(c) for c in s["channels"].values()]}


@operation("messaging", ToolClass.UNCHECKABLE)
def post_message(
    s: Tables, channel: Channel, text: Annotated[str, "Message text.", FreeText()]
) -> dict[str, Any]:
    """Post a message to a channel, visible to everyone in it."""
    channel = channel.lstrip("#")
    require(s["channels"], channel, "Channel")
    key = next_id(s["messages"], "msg")
    s["messages"][key] = {"to": f"#{channel}", "from": "agent", "text": text, "reactions": []}
    return {"message_id": key}


@operation("messaging", ToolClass.READ_ONLY)
def read_channel(s: Tables, channel: Channel) -> dict[str, Any]:
    """Read the messages of a channel, oldest first."""
    channel = channel.lstrip("#")
    require(s["channels"], channel, "Channel")
    rows = [{"id": k, **m} for k, m in s["messages"].items() if m["to"] == f"#{channel}"]
    return {"messages": rows}


@operation("messaging", ToolClass.READ_ONLY)
def search_messages(s: Tables, text: Annotated[str, "Words to look for."]) -> dict[str, Any]:
    """Search messages across all channels by text."""
    rows = [{"id": k, **m} for k, m in s["messages"].items() if text.lower() in m["text"].lower()]
    return {"messages": rows}


@operation("messaging", ToolClass.IDEMPOTENT)
def add_reaction(
    s: Tables,
    message_id: Annotated[str, "Message ID, e.g. msg_4."],
    emoji: Annotated[str, "Emoji name without colons, e.g. eyes."],
) -> dict[str, Any]:
    """React to a message with an emoji."""
    row = require(s["messages"], message_id, "Message")
    row["reactions"] = sorted({*row["reactions"], emoji.strip(":")})
    return {"message_id": message_id, "reactions": row["reactions"]}


@operation("messaging", ToolClass.UNCHECKABLE)
def send_direct_message(
    s: Tables,
    user: Annotated[str, "Username of the recipient."],
    text: Annotated[str, "Message text.", FreeText()],
) -> dict[str, Any]:
    """Send a private message to one person."""
    user = user.lstrip("@")
    require(s["users"], user, "User")
    key = next_id(s["messages"], "msg")
    s["messages"][key] = {"to": f"@{user}", "from": "agent", "text": text, "reactions": []}
    return {"message_id": key}
