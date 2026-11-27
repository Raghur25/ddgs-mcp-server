"""MCP server that exposes DuckDuckGo web search as a tool."""

import asyncio
import sys

from ddgs import DDGS
from ddgs.exceptions import DDGSException
from mcp.server.mcpserver import MCPServer

DEFAULT_MAX_RESULTS = 5
MAX_RESULTS_LIMIT = 30
DEFAULT_REGION = "us-en"

# Tier 1: tried first. Tier 2: only tried if tier 1 raises or returns nothing.
# ddgs's own "auto" always leads with wikipedia/grokipedia and limits
# concurrency for small max_results, so these tiers list real search engines
# explicitly instead. "google" and "bing" are not valid backend keys in this
# ddgs version (9.16.1) -- listing them is a silent no-op (ddgs logs a warning
# and drops them), so tier 1 sticks to backends that actually exist.
_TIER_1_BACKEND = "brave,yahoo"
_TIER_2_BACKEND = "duckduckgo,startpage,mojeek"

mcp = MCPServer("DuckDuckGo Search Server")


def _run_tier(ddgs: DDGS, query: str, max_results: int, region: str, backend: str) -> list[dict]:
    try:
        return list(ddgs.text(query, max_results=max_results, region=region, backend=backend))
    except DDGSException as exc:
        if "no results" in str(exc).lower():
            return []
        raise


def search_web(
    query: str,
    max_results: int = DEFAULT_MAX_RESULTS,
    region: str = DEFAULT_REGION,
) -> str:
    """Validate the request, run the search, and format the results as text.

    Kept separate from the MCP tool so it can be tested without a network call.
    """
    if not query.strip():
        return "Search failed: query must not be empty."

    limit = max(1, min(max_results, MAX_RESULTS_LIMIT))

    try:
        with DDGS() as ddgs:
            results = _run_tier(ddgs, query, limit, region, _TIER_1_BACKEND)
            if not results:
                results = _run_tier(ddgs, query, limit, region, _TIER_2_BACKEND)
    except DDGSException as exc:
        return f"Search failed: {exc}"

    if not results:
        return f"No results found for {query!r}."

    lines = []
    for index, result in enumerate(results, start=1):
        lines.append(f"{index}. {result.get('title', '(no title)')}")
        lines.append(f"   {result.get('href', '')}")
        body = result.get("body", "")
        if body:
            lines.append(f"   {body}")
    return "\n".join(lines)


@mcp.tool()
async def web_search(
    query: str,
    max_results: int = DEFAULT_MAX_RESULTS,
    region: str = DEFAULT_REGION,
) -> str:
    """Search the web with DuckDuckGo and return the top results.

    Args:
        query: The search query.
        max_results: Number of results to return, capped at 30.
        region: Region code such as "us-en", "uk-en", or "in-en".
    """
    # DDGS is blocking; run it off the event loop so other requests are not stalled.
    return await asyncio.to_thread(search_web, query, max_results, region)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "http":
        mcp.run(transport="streamable-http", host="127.0.0.1", port=8001)
    else:
        mcp.run()  # stdio by default
