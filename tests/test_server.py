import json
import sys

from mcp import Client, StdioServerParameters

from toolstorm.tasks import load_tasks
from toolstorm.tasks.spec import resolve
from toolstorm.tools import build_catalog
from toolstorm.tools.server import build_server
from toolstorm.tools.toolbox import Toolbox

TASKS = {t.id: t for t in load_tasks()}


async def test_chain_task_solved_over_mcp() -> None:
    task = TASKS["bump-version-pr-01"]
    box = Toolbox(task.new_world(), build_catalog(50))
    results: list[dict | None] = []
    async with Client(build_server(box)) as client:
        for step in task.gold:
            reply = await client.call_tool(step.tool, resolve(step.args, results))
            assert not reply.is_error
            results.append(json.loads(reply.content[0].text))
    assert task.grade(box.world) is None


async def test_lists_every_tool_across_pages_and_flags_errors() -> None:
    box = Toolbox(TASKS["close-one-issue-01"].new_world(), build_catalog(1000))
    async with Client(build_server(box)) as client:
        names, cursor = [], None
        while True:
            page = await client.list_tools(cursor=cursor)
            names += [t.name for t in page.tools]
            if not (cursor := page.next_cursor):
                break
        assert len(set(names)) == len(names) == 1001
        reply = await client.call_tool("github_close_issue", {"repo": "acme/api", "number": 9999})
        assert reply.is_error


async def test_cli_serves_over_stdio() -> None:
    params = StdioServerParameters(command=sys.executable, args=["-m", "toolstorm.cli", "serve"])
    async with Client(params) as client:
        assert len((await client.list_tools()).tools) == 51
