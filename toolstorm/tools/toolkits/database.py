"""Relational tables. Rows are keyed ``table/id``."""

from __future__ import annotations

from typing import Annotated, Any

from toolstorm.tools.spec import ToolClass, operation
from toolstorm.world import Row, Tables, ToolError, require

Table = Annotated[str, "Table name."]
Where = Annotated[dict[str, Any], "Column values that a row must equal. {} matches every row."]


def _check_columns(s: Tables, table: str, columns: dict[str, Any]) -> None:
    known = require(s["tables"], table, "Table")["columns"]
    unknown = sorted(set(columns) - set(known))
    if unknown:
        raise ToolError(f"Unknown columns {unknown} in {table}. Columns: {known}")


def _match(s: Tables, table: str, where: dict[str, Any]) -> dict[str, Row]:
    _check_columns(s, table, where)
    return {
        key: row
        for key, row in s["rows"].items()
        if key.startswith(f"{table}/") and all(row[c] == v for c, v in where.items())
    }


@operation("database", ToolClass.READ_ONLY)
def list_tables(s: Tables) -> dict[str, Any]:
    """List the tables of the database."""
    return {"tables": sorted(s["tables"])}


@operation("database", ToolClass.READ_ONLY)
def describe_table(s: Tables, table: Table) -> dict[str, Any]:
    """Show the column names of a table."""
    return {"table": table, "columns": require(s["tables"], table, "Table")["columns"]}


@operation("database", ToolClass.READ_ONLY)
def query_rows(s: Tables, table: Table, where: Where) -> dict[str, Any]:
    """Return the rows of a table that match column values."""
    rows = list(_match(s, table, where).values())
    return {"count": len(rows), "rows": [dict(r) for r in rows]}


@operation("database", ToolClass.CHECKABLE)
def insert_row(
    s: Tables, table: Table, values: Annotated[dict[str, Any], "Column values, without id."]
) -> dict[str, Any]:
    """Insert one row. The id is assigned by the database."""
    _check_columns(s, table, values)
    if "id" in values:
        raise ToolError("id is assigned by the database")
    ids = [int(k.split("/")[1]) for k in s["rows"] if k.startswith(f"{table}/")]
    new_id = max(ids, default=0) + 1
    empty = dict.fromkeys(s["tables"][table]["columns"])
    s["rows"][f"{table}/{new_id}"] = {**empty, **values, "id": new_id}
    return {"id": new_id}


@operation("database", ToolClass.IDEMPOTENT)
def update_rows(
    s: Tables,
    table: Table,
    where: Where,
    values: Annotated[dict[str, Any], "Columns to change and their new values."],
) -> dict[str, Any]:
    """Update every row that matches column values."""
    _check_columns(s, table, values)
    if "id" in values:
        raise ToolError("id cannot be changed")
    rows = _match(s, table, where)
    for row in rows.values():
        row.update(values)
    return {"updated": len(rows)}


@operation("database", ToolClass.IDEMPOTENT)
def delete_rows(s: Tables, table: Table, where: Where) -> dict[str, Any]:
    """Delete every row that matches column values."""
    keys = list(_match(s, table, where))
    for key in keys:
        del s["rows"][key]
    return {"deleted": len(keys)}
