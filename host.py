"""LLM host that connects an OpenAI-compatible model to the search MCP server.
"""

from __future__ import annotations

import asyncio
import io
import json
import os
import sys
from typing import Any, cast

from dotenv import load_dotenv
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult, TextContent, Tool
from openai import AsyncOpenAI
from openai.types.chat import ChatCompletionMessageParam
from openai.types.chat.chat_completion_assistant_message_param import (
    ChatCompletionAssistantMessageParam,
)
from openai.types.chat.chat_completion_function_tool_param import (
    ChatCompletionFunctionToolParam,
)
from openai.types.chat.chat_completion_message_function_tool_call import (
    ChatCompletionMessageFunctionToolCall,
)

DEFAULT_MCP_URL = "http://127.0.0.1:8001/mcp"
DEFAULT_PROMPT = "Who is the new lead actor for James Bond?"
MAX_TOOL_ROUNDS = 10
MAX_TOOL_OUTPUT_CHARS = 10000

# Windows consoles default to cp1252 and search snippets contain non-ASCII text.
if isinstance(sys.stdout, io.TextIOWrapper):
    sys.stdout.reconfigure(encoding="utf-8")

def to_openai_tool(tool: Tool) -> ChatCompletionFunctionToolParam:
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description or "",
            "parameters": tool.input_schema,
        },
    }


def tool_result_text(result: CallToolResult) -> str:
    """Flatten MCP content blocks into the plain text the model receives."""
    parts = [
        content.text if isinstance(content, TextContent) else str(content)
        for content in result.content
    ]
    text = "\n".join(parts) if parts else "(tool returned no content)"
    return f"Tool error: {text}" if result.is_error else text


async def call_tool(
    session: ClientSession,
    call: ChatCompletionMessageFunctionToolCall,
    available_tools: set[str],
) -> str:
    """Execute one model-requested tool call and return text for the model."""
    try:
        arguments = json.loads(call.function.arguments or "{}")
    except json.JSONDecodeError as exc:
        return f"Tool error: invalid JSON arguments ({exc})"
    if not isinstance(arguments, dict):
        return "Tool error: arguments must be a JSON object."

    print(f"  -> {call.function.name}({json.dumps(arguments, ensure_ascii=False)})")
    if call.function.name not in available_tools:
        # Models sometimes invent plausible tools; tell the model what exists.
        return (
            f"Tool error: unknown tool {call.function.name!r}. "
            f"Available tools: {', '.join(sorted(available_tools))}."
        )

    try:
        result = await session.call_tool(call.function.name, arguments=arguments)
    except Exception as exc:  # noqa: BLE001 -- MCPError and transport errors share no common base; a failed call must become text, not crash the loop.
        return f"Tool error: {exc}"

    text = tool_result_text(result)
    preview = text[:MAX_TOOL_OUTPUT_CHARS]
    suffix = "..." if len(text) > MAX_TOOL_OUTPUT_CHARS else ""
    print(f"  <- {preview}{suffix}")
    return text


async def run(llm: AsyncOpenAI, session: ClientSession, prompt: str, model: str) -> None:
    mcp_tools = (await session.list_tools()).tools
    tools = [to_openai_tool(tool) for tool in mcp_tools]
    available_tools = {tool.name for tool in mcp_tools}
    print(f"Model: {model}")
    print(f"Tools: {sorted(available_tools)}")
    print(f"User: {prompt}\n")

    messages: list[ChatCompletionMessageParam] = [
        {
            "role": "system",
            "content": (
                "You are a helpful assistant. Use the available tools whenever "
                "they would improve the answer, then answer the user directly. "
                "Only call the tools provided; never invent tool names. Prefer one "
                "or two focused searches; once you have enough evidence, stop and answer."
            ),
        },
        {"role": "user", "content": prompt},
    ]

    for _ in range(MAX_TOOL_ROUNDS):
        response = await llm.chat.completions.create(
            model=model,
            messages=messages,
            tools=tools,
        )
        message = response.choices[0].message

        if not message.tool_calls:
            print(f"Assistant: {message.content or '(empty response)'}")
            return

        messages.append(
            cast(
                ChatCompletionAssistantMessageParam,
                {
                    "role": "assistant",
                    "content": message.content,
                    "tool_calls": cast(
                        Any, [call.model_dump() for call in message.tool_calls]
                    ),
                },
            )
        )

        for tool_call in message.tool_calls:
            if isinstance(tool_call, ChatCompletionMessageFunctionToolCall):
                output = await call_tool(session, tool_call, available_tools)
            else:
                output = "Tool error: unsupported tool call type."

            messages.append(
                {"role": "tool", "tool_call_id": tool_call.id, "content": output}
            )

    # Some models keep searching for a perfect source. Force an answer from the
    # evidence already gathered rather than ending the run with nothing.
    print(f"Tool budget ({MAX_TOOL_ROUNDS}) reached; asking the model to answer.")
    final_messages: list[ChatCompletionMessageParam] = [
        *messages,
        {
            "role": "user",
            "content": (
                "Stop searching. Answer the original question now using the tool "
                "results above. If they are inconclusive, say so."
            ),
        },
    ]
    final = await llm.chat.completions.create(model=model, messages=final_messages)
    print(f"Assistant: {final.choices[0].message.content or '(empty response)'}")


async def main() -> None:
    load_dotenv()

    missing = [name for name in ("OPENAI_BASE_URL", "OPENAI_API_KEY", "OPENAI_MODEL") if not os.environ.get(name)]
    if missing:
        raise SystemExit(
            f"Missing {', '.join(missing)}. Add them to .env (see README) or export them in your shell."
        )

    base_url = os.environ["OPENAI_BASE_URL"]
    api_key = os.environ["OPENAI_API_KEY"]
    model = os.environ["OPENAI_MODEL"]
    mcp_url = os.environ.get("MCP_URL", DEFAULT_MCP_URL)
    prompt = " ".join(sys.argv[1:]).strip() or DEFAULT_PROMPT

    llm = AsyncOpenAI(base_url=base_url, api_key=api_key, timeout=120.0)
    try:
        async with (
            streamable_http_client(mcp_url) as (read, write, *_),
            ClientSession(read, write) as session,
        ):
            await session.initialize()
            print(f"Connected to MCP server at {mcp_url}")
            await run(llm, session, prompt, model)
    finally:
        await llm.close()


if __name__ == "__main__":
    asyncio.run(main())
