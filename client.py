"""Smoke-test client for the search server over Streamable HTTP."""

import asyncio
import io
import sys

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.types import TextContent

MCP_URL = "http://127.0.0.1:8001/mcp"

# Search snippets contain non-ASCII text; the Windows console defaults to cp1252.
if isinstance(sys.stdout, io.TextIOWrapper):
    sys.stdout.reconfigure(encoding="utf-8")


async def main():
    async with (
        streamable_http_client(MCP_URL) as (read, write, *_),
        ClientSession(read, write) as session,
    ):
        await session.initialize()
        tools = await session.list_tools()
        print("Tools:", [t.name for t in tools.tools])

        result = await session.call_tool(
            "web_search",
            arguments={"query": "Model Context Protocol", "max_results": 3},
        )
        for content in result.content:
            print(content.text if isinstance(content, TextContent) else content)


asyncio.run(main())
