"""Serve a catalog over the Model Context Protocol."""

from __future__ import annotations

import json

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from toolstorm import __version__
from toolstorm.tools.spec import ToolClass, ToolSpec
from toolstorm.tools.toolbox import SUBMIT_ANSWER, SUBMIT_DESCRIPTION, SUBMIT_SCHEMA, Toolbox

PAGE_SIZE = 200


def _to_mcp(spec: ToolSpec) -> types.Tool:
    return types.Tool(
        name=spec.name,
        description=spec.description,
        input_schema=spec.input_schema,
        annotations=types.ToolAnnotations(
            read_only_hint=spec.tool_class is ToolClass.READ_ONLY,
            idempotent_hint=spec.tool_class in (ToolClass.READ_ONLY, ToolClass.IDEMPOTENT),
        ),
    )


def build_server(toolbox: Toolbox) -> Server:
    """An MCP server whose tools act on the toolbox's world."""
    tools = [_to_mcp(spec) for spec in toolbox.catalog.tools]
    tools.append(
        types.Tool(name=SUBMIT_ANSWER, description=SUBMIT_DESCRIPTION, input_schema=SUBMIT_SCHEMA)
    )

    async def list_tools(
        _ctx: object, params: types.PaginatedRequestParams | None
    ) -> types.ListToolsResult:
        start = int(params.cursor) if params and params.cursor else 0
        end = start + PAGE_SIZE
        return types.ListToolsResult(
            tools=tools[start:end], next_cursor=str(end) if end < len(tools) else None
        )

    async def call_tool(_ctx: object, params: types.CallToolRequestParams) -> types.CallToolResult:
        record = toolbox.call(params.name, dict(params.arguments or {}))
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=json.dumps(record.content))],
            is_error=not record.ok,
        )

    return Server(
        "toolstorm", version=__version__, on_list_tools=list_tools, on_call_tool=call_tool
    )


async def serve_stdio(toolbox: Toolbox) -> None:
    server = build_server(toolbox)
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())
