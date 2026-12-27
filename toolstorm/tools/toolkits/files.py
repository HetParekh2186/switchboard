"""File storage."""

from __future__ import annotations

from typing import Annotated, Any

from toolstorm.tools.spec import ToolClass, operation
from toolstorm.world import Tables, ToolError, require

Path = Annotated[str, "Absolute path, e.g. /notes/plan.md."]


@operation("files", ToolClass.READ_ONLY)
def read_file(s: Tables, path: Path) -> dict[str, Any]:
    """Read the full content of a file."""
    return {"path": path, "content": require(s["files"], path, "File")["content"]}


@operation("files", ToolClass.IDEMPOTENT)
def write_file(
    s: Tables, path: Path, content: Annotated[str, "Full new content of the file."]
) -> dict[str, Any]:
    """Write a file, creating it or replacing its whole content."""
    s["files"][path] = {"content": content}
    return {"path": path, "bytes": len(content.encode())}


@operation("files", ToolClass.CHECKABLE)
def append_file(
    s: Tables, path: Path, content: Annotated[str, "Text to add at the end."]
) -> dict[str, Any]:
    """Add text to the end of an existing file."""
    row = require(s["files"], path, "File")
    row["content"] += content
    return {"path": path, "bytes": len(row["content"].encode())}


@operation("files", ToolClass.READ_ONLY)
def list_directory(s: Tables, path: Path) -> dict[str, Any]:
    """List every file under a directory, including subdirectories."""
    prefix = path.rstrip("/") + "/"
    return {"files": sorted(p for p in s["files"] if p.startswith(prefix))}


@operation("files", ToolClass.CHECKABLE)
def move_file(
    s: Tables, source: Path, destination: Annotated[str, "Absolute target path."]
) -> dict[str, Any]:
    """Move or rename a file. Fails if the destination exists."""
    require(s["files"], source, "File")
    if destination in s["files"]:
        raise ToolError(f"Destination already exists: {destination}")
    s["files"][destination] = s["files"].pop(source)
    return {"source": source, "destination": destination}


@operation("files", ToolClass.CHECKABLE)
def delete_file(s: Tables, path: Path) -> dict[str, Any]:
    """Permanently delete a file."""
    require(s["files"], path, "File")
    del s["files"][path]
    return {"path": path, "deleted": True}


@operation("files", ToolClass.READ_ONLY)
def search_files(s: Tables, text: Annotated[str, "Text to look for."]) -> dict[str, Any]:
    """Find files whose content contains a text."""
    return {
        "files": sorted(p for p, f in s["files"].items() if text.lower() in f["content"].lower())
    }
