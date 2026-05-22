"""
Claude API helpers.

Two patterns used throughout this codebase:

1. TOOL USE — agent calls tools mid-reasoning (e.g. "fetch contact from CRM")
2. STRUCTURED OUTPUT — final answer forced into a typed Pydantic model

See README for explanation of when to use each.
"""
from __future__ import annotations
import json
import os
from typing import Any, TypeVar
import anthropic
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)

# Single shared client (re-used across agents for connection pooling)
_client: anthropic.AsyncAnthropic | None = None


def get_client() -> anthropic.AsyncAnthropic:
    global _client
    if _client is None:
        _client = anthropic.AsyncAnthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
    return _client


# ── Structured output ────────────────────────────────────────────────────────

async def structured_completion(
    prompt: str,
    output_schema: type[T],
    system: str = "You are a precise analyst. Always respond in the exact JSON format requested.",
    model: str = "claude-sonnet-4-20250514",
    max_tokens: int = 2048,
) -> T:
    """
    Ask Claude a question, force the answer into a Pydantic model.

    Example:
        score = await structured_completion(
            prompt=f"Score this sales call transcript:\n\n{transcript}",
            output_schema=CallScore,
        )
        print(score.overall_score)  # typed int, no parsing needed
    """
    schema_json = json.dumps(output_schema.model_json_schema(), indent=2)
    full_system = (
        f"{system}\n\n"
        f"Respond ONLY with a JSON object matching this schema:\n{schema_json}\n"
        "No markdown fences, no explanation — pure JSON only."
    )

    client = get_client()
    message = await client.messages.create(
        model=model,
        max_tokens=max_tokens,
        system=full_system,
        messages=[{"role": "user", "content": prompt}],
    )

    raw = message.content[0].text.strip()
    # Strip markdown fences if Claude adds them despite instructions
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1].rsplit("```", 1)[0]

    return output_schema.model_validate_json(raw)


# ── Tool use ─────────────────────────────────────────────────────────────────

ToolDefinition = dict[str, Any]


async def tool_use_loop(
    prompt: str,
    tools: list[ToolDefinition],
    tool_handler: dict[str, Any],  # name -> async callable
    system: str = "You are an autonomous ops agent. Use tools to gather data, then return your final answer.",
    model: str = "claude-sonnet-4-20250514",
    max_tokens: int = 4096,
    max_iterations: int = 10,
) -> str:
    """
    Run a Claude tool-use loop until Claude stops calling tools and returns text.

    `tool_handler` maps tool name -> async function that receives tool input dict.

    Example:
        result = await tool_use_loop(
            prompt="Fetch the last 10 calls from Close CRM and summarise win rate",
            tools=[close_search_tool_def],
            tool_handler={"close_search_calls": close_client.search_calls},
        )
    """
    client = get_client()
    messages: list[dict] = [{"role": "user", "content": prompt}]

    for _ in range(max_iterations):
        response = await client.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system,
            tools=tools,
            messages=messages,
        )

        # Append assistant turn
        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason == "end_turn":
            # Claude is done — extract final text
            for block in response.content:
                if hasattr(block, "text"):
                    return block.text
            return ""

        if response.stop_reason != "tool_use":
            break

        # Process every tool call Claude requested
        tool_results = []
        for block in response.content:
            if block.type != "tool_use":
                continue

            handler = tool_handler.get(block.name)
            if handler is None:
                result_content = f"Error: no handler registered for tool '{block.name}'"
            else:
                try:
                    result = await handler(**block.input)
                    result_content = json.dumps(result) if not isinstance(result, str) else result
                except Exception as exc:
                    result_content = f"Tool error: {exc}"

            tool_results.append({
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": result_content,
            })

        messages.append({"role": "user", "content": tool_results})

    return "Max iterations reached without final answer."
