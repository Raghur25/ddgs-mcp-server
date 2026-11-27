# ddgs-mcp-server

An MCP server that exposes web search as a tool, backed by the [`ddgs`](https://pypi.org/project/ddgs/) library (DuckDuckGo metasearch). Runs over **stdio** for desktop clients or **Streamable HTTP** for network clients.

This is the companion to `mcp-transport-lab`: that repo isolates the transport, this one adds a tool with a real, fallible dependency.

## Tool

```python
web_search(query: str, max_results: int = 5, region: str = "us-en") -> str
```

- `max_results` is clamped to 1–30.
- Returns numbered results (title, URL, snippet) as plain text.
- Failures come back as a `Search failed: ...` string instead of an exception, so an agent's tool loop survives a transient block.

## Setup

Requires Python 3.13+ and [uv](https://docs.astral.sh/uv/).

```powershell
uv sync
```

## Run

```powershell
uv run python server.py        # stdio
uv run python server.py http   # Streamable HTTP on http://127.0.0.1:8001/mcp
```

Port `8001` is deliberate: `mcp-transport-lab` uses `8000`, so both servers can run side by side.

Smoke test against the HTTP server with the official MCP Inspector:

```powershell
uv run mcp dev server.py
```

## Host app (LLM + tools)

`host.py` is the model-driven host. It connects to the MCP server, passes
`web_search` to an OpenAI-compatible chat endpoint, executes the tool calls the
model requests, and returns the model's final answer.

Create `.env` in the repo root (already git-ignored):

```dotenv
OPENAI_BASE_URL=http://your-endpoint/v1
OPENAI_API_KEY=your-key
OPENAI_MODEL=your-model-name   # any model your endpoint serves, e.g. qwen3, llama3, gpt-4o
# Optional; defaults to the server started above
# MCP_URL=http://127.0.0.1:8001/mcp
```

Then run the server and the host in separate terminals:

```powershell
uv run python server.py http
uv run python host.py
uv run python host.py "What are the latest MCP transport changes?"   # custom prompt
```

## Test

```powershell
uv run python -m unittest discover -s tests -t . -v
```

The tests patch `DDGS`, so they never touch the network.

## Caveats

`ddgs` scrapes DuckDuckGo; it is not an official API. Expect rate limiting, occasional breakage when the site changes, and no availability guarantee. Fine for learning and local tooling, not something to put behind a production SLA.
