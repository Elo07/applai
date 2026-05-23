"""
src/shared/llm.py
Thin wrapper around the OpenAI-compatible OpenRouter API.
Handles retries, structured output parsing, debug logging, and tool-use loops.
"""
from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any, Type, TypeVar

from openai import AsyncOpenAI
from pydantic import BaseModel
from tenacity import retry, stop_after_attempt, wait_exponential

from src.shared.config import settings
from src.shared.logger import get_logger

if TYPE_CHECKING:
    from src.shared.search import SearchTool

log = get_logger(__name__)

T = TypeVar("T", bound=BaseModel)

_client = AsyncOpenAI(
    api_key=settings.openrouter_api_key,
    base_url=settings.openrouter_base_url,
)


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
async def chat(
    messages: list[dict[str, Any]],
    *,
    model: str | None = None,
    temperature: float = 0.2,
    max_tokens: int = 4096,
) -> str:
    """Plain chat completion — returns the assistant's text."""
    m = model or settings.openrouter_model
    log.debug(f"[bold]LLM call[/bold] model={m} max_tokens={max_tokens}")

    resp = await _client.chat.completions.create(
        model=m,
        messages=messages,  # type: ignore[arg-type]
        temperature=temperature,
        max_tokens=max_tokens,
    )

    usage = resp.usage
    if usage:
        log.debug(
            f"LLM usage  prompt={usage.prompt_tokens} "
            f"completion={usage.completion_tokens} "
            f"total={usage.total_tokens}"
        )

    content = resp.choices[0].message.content or ""
    return content


async def structured_chat(
    messages: list[dict[str, Any]],
    schema: Type[T],
    *,
    model: str | None = None,
    temperature: float = 0.1,
    max_tokens: int = 4096,
    max_attempts: int = 3,
) -> T:
    """
    Chat completion that returns a validated Pydantic model.
    Instructs the LLM to respond with JSON matching the schema.

    On validation failure, appends the bad response + error to the conversation
    so the LLM can self-correct on the next attempt (rather than blindly retrying
    with identical messages).
    """
    m = model or settings.openrouter_model
    schema_json = json.dumps(schema.model_json_schema(), indent=2)

    # Inject schema instruction into the system turn
    system_injection = (
        "You MUST respond with valid JSON only — no markdown fences, "
        "no preamble, no explanation. "
        f"Your JSON must conform exactly to this schema:\n{schema_json}"
    )

    # Prepend or merge into system message
    augmented: list[dict[str, Any]] = []
    has_system = messages and messages[0]["role"] == "system"
    if has_system:
        augmented.append(
            {"role": "system", "content": messages[0]["content"] + "\n\n" + system_injection}
        )
        augmented.extend(messages[1:])
    else:
        augmented.append({"role": "system", "content": system_injection})
        augmented.extend(messages)

    last_exc: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        log.debug(f"[bold]Structured LLM call[/bold] schema={schema.__name__} model={m} attempt={attempt}/{max_attempts}")

        resp = await _client.chat.completions.create(
            model=m,
            messages=augmented,  # type: ignore[arg-type]
            temperature=temperature,
            max_tokens=max_tokens,
            response_format={"type": "json_object"},
        )

        usage = resp.usage
        if usage:
            log.debug(
                f"LLM usage  prompt={usage.prompt_tokens} "
                f"completion={usage.completion_tokens} "
                f"total={usage.total_tokens}"
            )

        raw = resp.choices[0].message.content or "{}"
        log.debug(f"Raw LLM response (first 300 chars): {raw[:300]}")

        try:
            parsed = schema.model_validate_json(raw)
            log.debug(f"Structured output validation: [green]passed[/green] ({schema.__name__})")
            return parsed
        except Exception as exc:
            last_exc = exc
            log.warning(f"Structured output validation [red]failed[/red] (attempt {attempt}/{max_attempts}): {exc}")
            log.debug(f"Full raw response: {raw}")

            if attempt < max_attempts:
                # Self-correction: show the LLM what it got wrong so it can fix it
                augmented.append({"role": "assistant", "content": raw})
                augmented.append({
                    "role": "user",
                    "content": (
                        f"Your JSON response failed schema validation with this error:\n{exc}\n\n"
                        "Please fix the issue and respond with valid JSON only — "
                        "no markdown fences, no explanation."
                    ),
                })

    raise last_exc  # type: ignore[misc]


# ── Tool definition for LLM-driven web search ─────────────────────────────────

_WEB_SEARCH_TOOL: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "web_search",
        "description": (
            "Search the web for information about a company, job role, or related topic. "
            "Use this to research company size, industry, culture, and recent news."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The search query to execute",
                }
            },
            "required": ["query"],
        },
    },
}


async def research_chat(
    messages: list[dict[str, Any]],
    search_tool: "SearchTool",
    *,
    model: str | None = None,
    max_steps: int | None = None,
    temperature: float = 0.2,
    max_tokens: int = 2000,
) -> str:
    """
    Agentic chat loop where the LLM can call web_search to gather information.

    The LLM decides what queries to run based on the conversation context.
    Continues until the LLM produces a final text response or max_steps is reached.

    Args:
        messages:    Initial conversation (system + user messages).
        search_tool: SearchTool instance (enforces call-count limit).
        max_steps:   Max loop iterations (defaults to settings.max_agent_steps).
        model:       Override model string.
        temperature: Sampling temperature.
        max_tokens:  Max tokens for each LLM call.

    Returns:
        The LLM's final text response after research is complete.
    """
    m = model or settings.openrouter_model
    steps = max_steps or settings.max_agent_steps
    working: list[Any] = list(messages)

    for step in range(steps):
        log.debug(f"Research loop step {step + 1}/{steps}")

        resp = await _client.chat.completions.create(
            model=m,
            messages=working,  # type: ignore[arg-type]
            tools=[_WEB_SEARCH_TOOL],  # type: ignore[arg-type]
            temperature=temperature,
            max_tokens=max_tokens,
        )

        msg = resp.choices[0].message

        if not msg.tool_calls:
            # LLM has finished — return final answer
            usage = resp.usage
            if usage:
                log.debug(
                    f"Research complete  prompt={usage.prompt_tokens} "
                    f"completion={usage.completion_tokens}"
                )
            return msg.content or ""

        # Append assistant turn (with tool_calls)
        working.append(msg)

        # Execute each tool call and append results
        for tc in msg.tool_calls:
            args = json.loads(tc.function.arguments)
            query: str = args.get("query", "")
            log.debug(f"[bold]Tool call:[/bold] web_search({query!r})")

            results = await search_tool.search(query, max_results=3)
            result_text = search_tool.results_to_text(results, max_chars=1500)

            working.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": result_text or "No results found for this query.",
                }
            )

    # Max steps reached — ask for a summary of what was gathered
    log.warning(f"Research loop hit max_steps={steps}; requesting final summary")
    working.append(
        {
            "role": "user",
            "content": "Please provide your final summary based on what you have found so far.",
        }
    )
    resp = await _client.chat.completions.create(
        model=m,
        messages=working,  # type: ignore[arg-type]
        temperature=temperature,
        max_tokens=max_tokens,
    )
    return resp.choices[0].message.content or ""