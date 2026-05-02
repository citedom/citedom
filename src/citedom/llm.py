# ABOUTME: LLM client module wrapping the OpenAI Chat Completions and Responses APIs.
# ABOUTME: Provides chat(), think(), and function_call() methods with per-use-case model config.

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
from typing import Any

from openai import AsyncOpenAI

from citedom.config import get_config

logger = logging.getLogger(__name__)

# Initialize Logfire observability
def _init_observability() -> bool:
    """Initialize observability tools. Returns True if Logfire is available."""
    try:
        from citedom.observability import configure_logfire, instrument_openai

        configure_logfire()
        instrument_openai()
        return True
    except Exception as e:
        logger.debug("Logfire not available: %s", e)
        return False


_logfire_enabled = _init_observability()


class LLMClient:
    """Client for OpenAI API interactions with retry logic and usage tracking.

    Uses the Chat Completions API (``chat()``) for fast tasks and the
    Responses API (``think()``, ``function_call()``) for reasoning and structured output.
    """

    def __init__(self, model: str | None = None) -> None:
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise ValueError(
                "OPENAI_API_KEY environment variable is required. "
                "Set it before creating an LLMClient instance."
            )
        cfg = get_config().llm
        self.model = model if model else cfg.page_analysis.model
        self._client = AsyncOpenAI(api_key=api_key)
        self.total_prompt_tokens = 0
        self.total_completion_tokens = 0

    @property
    def total_tokens(self) -> int:
        """Total tokens consumed across all requests."""
        return self.total_prompt_tokens + self.total_completion_tokens

    # ------------------------------------------------------------------
    # Chat Completions API — fast tasks
    # ------------------------------------------------------------------

    async def chat(
        self,
        messages: list[dict],
        temperature: float = 0.3,
        max_tokens: int = 4096,
    ) -> str:
        """Send a chat completion request with retry logic.

        Args:
            messages: List of message dicts with 'role' and 'content' keys.
            temperature: Sampling temperature.
            max_tokens: Maximum tokens in the response.

        Returns:
            The assistant's response text.
        """
        max_attempts = get_config().llm.max_attempts

        # gpt-5 family models are reasoning models that only support temperature=1.
        # They also require max_completion_tokens instead of max_tokens.
        is_reasoning_model = self.model.startswith("gpt-5") or self.model.startswith("o")

        start_time = time.monotonic()
        success = False
        error_msg = None

        for attempt in range(1, max_attempts + 1):
            try:
                kwargs: dict = {
                    "model": self.model,
                    "messages": messages,
                    "max_completion_tokens": max_tokens,
                }
                # Reasoning models only accept temperature=1 (the default)
                if not is_reasoning_model:
                    kwargs["temperature"] = temperature

                response = await self._client.chat.completions.create(**kwargs)
                if response.usage:
                    self.total_prompt_tokens += response.usage.prompt_tokens
                    self.total_completion_tokens += response.usage.completion_tokens

                    # Log to Logfire
                    if _logfire_enabled:
                        from citedom.observability import trace_llm_call

                        duration_ms = (time.monotonic() - start_time) * 1000
                        trace_llm_call(
                            model=self.model,
                            task="chat",
                            prompt_tokens=response.usage.prompt_tokens,
                            completion_tokens=response.usage.completion_tokens,
                            duration_ms=duration_ms,
                            success=True,
                        )

                success = True
                return response.choices[0].message.content or ""

            except Exception as e:
                error_msg = str(e)
                if attempt == max_attempts:
                    logger.exception(
                        "LLM chat request failed after %d attempts", max_attempts
                    )
                    if _logfire_enabled:
                        from citedom.observability import trace_llm_call

                        duration_ms = (time.monotonic() - start_time) * 1000
                        trace_llm_call(
                            model=self.model,
                            task="chat",
                            duration_ms=duration_ms,
                            success=False,
                            error=error_msg,
                        )
                    raise
                backoff = 2 ** (attempt - 1)
                logger.warning(
                    "LLM chat request failed (attempt %d/%d), retrying in %ds",
                    attempt,
                    max_attempts,
                    backoff,
                )
                await asyncio.sleep(backoff)

        # Unreachable, but satisfies type checkers
        raise RuntimeError("Exhausted retries")  # pragma: no cover

    # ------------------------------------------------------------------
    # Responses API — thinking/reasoning tasks
    # ------------------------------------------------------------------

    async def think(
        self,
        prompt: str,
        *,
        instructions: str = "",
        model: str | None = None,
        reasoning_effort: str | None = None,
    ) -> str:
        """Send a request via the Responses API with reasoning enabled.

        Args:
            prompt: The user-facing prompt / question.
            instructions: System-level instructions (maps to the ``instructions`` param).
            model: Model to use. Defaults to executive_summary config.
            reasoning_effort: One of "none", "minimal", "low", "medium", "high", "xhigh".
                Defaults to executive_summary config.

        Returns:
            The model's response text.
        """
        cfg = get_config().llm
        task_cfg = cfg.executive_summary
        effective_model = model if model else task_cfg.model
        effective_effort = reasoning_effort if reasoning_effort else task_cfg.reasoning_effort
        max_attempts = cfg.max_attempts

        start_time = time.monotonic()
        success = False
        error_msg = None

        for attempt in range(1, max_attempts + 1):
            try:
                response = await self._client.responses.create(
                    model=effective_model,
                    instructions=instructions or None,
                    input=prompt,
                    reasoning={"effort": effective_effort, "summary": "auto"},
                )
                if response.usage:
                    self.total_prompt_tokens += response.usage.input_tokens
                    self.total_completion_tokens += response.usage.output_tokens

                    # Log to Logfire
                    if _logfire_enabled:
                        from citedom.observability import trace_llm_call

                        duration_ms = (time.monotonic() - start_time) * 1000
                        trace_llm_call(
                            model=effective_model,
                            task="think",
                            prompt_tokens=response.usage.input_tokens,
                            completion_tokens=response.usage.output_tokens,
                            duration_ms=duration_ms,
                            success=True,
                        )

                success = True
                return response.output_text or ""

            except Exception as e:
                error_msg = str(e)
                if attempt == max_attempts:
                    logger.exception(
                        "Responses API request failed after %d attempts", max_attempts
                    )
                    if _logfire_enabled:
                        from citedom.observability import trace_llm_call

                        duration_ms = (time.monotonic() - start_time) * 1000
                        trace_llm_call(
                            model=effective_model,
                            task="think",
                            duration_ms=duration_ms,
                            success=False,
                            error=error_msg,
                        )
                    raise
                backoff = 2 ** (attempt - 1)
                logger.warning(
                    "Responses API request failed (attempt %d/%d), retrying in %ds",
                    attempt,
                    max_attempts,
                    backoff,
                )
                await asyncio.sleep(backoff)

        raise RuntimeError("Exhausted retries")  # pragma: no cover

    # ------------------------------------------------------------------
    # Responses API — function calling
    # ------------------------------------------------------------------

    async def function_call(
        self,
        *,
        instructions: str,
        prompt: str,
        tool: dict[str, Any],
        model: str | None = None,
        reasoning_effort: str | None = None,
    ) -> dict[str, Any]:
        """Call the Responses API with a function tool and return parsed arguments.

        Uses strict mode to guarantee the response conforms to the tool schema.
        The model is forced to call the specified function via tool_choice.

        Args:
            instructions: System-level instructions for the model.
            prompt: The user-facing prompt / content to analyze.
            tool: A function tool definition dict with name, description, and parameters.
            model: Model override. Callers should pass from their use-case config.
            reasoning_effort: Reasoning effort override. Callers should pass from config.

        Returns:
            The parsed JSON arguments from the function call.

        Raises:
            ValueError: If the model response contains no function call.
        """
        cfg = get_config().llm
        max_attempts = cfg.max_attempts
        effective_model = model or cfg.page_analysis.model

        # Build reasoning param only if an effort level is provided.
        reasoning_param = {"effort": reasoning_effort, "summary": "auto"} if reasoning_effort else None

        start_time = time.monotonic()
        task_name = tool.get("name", "unknown")

        for attempt in range(1, max_attempts + 1):
            try:
                kwargs: dict[str, Any] = {
                    "model": effective_model,
                    "instructions": instructions,
                    "input": prompt,
                    "tools": [tool],
                    "tool_choice": {
                        "type": "function",
                        "name": tool["name"],
                    },
                }
                if reasoning_param:
                    kwargs["reasoning"] = reasoning_param

                response = await self._client.responses.create(**kwargs)
                if response.usage:
                    self.total_prompt_tokens += response.usage.input_tokens
                    self.total_completion_tokens += response.usage.output_tokens

                    # Log to Logfire
                    if _logfire_enabled:
                        from citedom.observability import trace_llm_call

                        duration_ms = (time.monotonic() - start_time) * 1000
                        trace_llm_call(
                            model=effective_model,
                            task=task_name,
                            prompt_tokens=response.usage.input_tokens,
                            completion_tokens=response.usage.output_tokens,
                            duration_ms=duration_ms,
                            success=True,
                        )

                # Extract the function call from the response output
                for item in response.output:
                    if item.type == "function_call":
                        return json.loads(item.arguments)

                raise ValueError(
                    f"No function call in response for tool '{tool['name']}'"
                )

            except Exception as e:
                if attempt == max_attempts:
                    logger.exception(
                        "Function call request failed after %d attempts", max_attempts
                    )
                    if _logfire_enabled:
                        from citedom.observability import trace_llm_call

                        duration_ms = (time.monotonic() - start_time) * 1000
                        trace_llm_call(
                            model=effective_model,
                            task=task_name,
                            duration_ms=duration_ms,
                            success=False,
                            error=str(e),
                        )
                    raise
                backoff = 2 ** (attempt - 1)
                logger.warning(
                    "Function call request failed (attempt %d/%d), retrying in %ds",
                    attempt,
                    max_attempts,
                    backoff,
                )
                await asyncio.sleep(backoff)

        raise RuntimeError("Exhausted retries")  # pragma: no cover

    # ------------------------------------------------------------------
    # Convenience methods
    # ------------------------------------------------------------------

    async def evaluate_geval(self, prompt: str, temperature: float | None = None) -> float:
        """Send a G-Eval prompt and parse a numeric score (1-5) from the response.

        The LLM is instructed to return only a single number between 1 and 5.
        If parsing fails, returns 0.0.

        Args:
            prompt: The evaluation prompt describing the scoring criteria and content.
            temperature: Sampling temperature. Defaults to geval config.

        Returns:
            A float score between 1.0 and 5.0, or 0.0 on parse failure.
        """
        geval_cfg = get_config().llm.geval
        if temperature is None:
            temperature = geval_cfg.temperature

        messages = [
            {
                "role": "system",
                "content": (
                    "You are grading content quality on a 1-5 scale. "
                    "Return only a single number between 1 and 5."
                ),
            },
            {"role": "user", "content": prompt},
        ]

        response_text = await self.chat(messages, temperature=temperature, max_tokens=geval_cfg.max_tokens)

        # Parse the first number found in the response
        match = re.search(r"(\d+\.?\d*)", response_text.strip())
        if not match:
            logger.warning("Could not parse G-Eval score from response: %s", response_text)
            return 0.0

        score = float(match.group(1))
        # Clamp to valid range
        score = max(geval_cfg.score_clamp_min, min(geval_cfg.score_clamp_max, score))
        return score

    async def analyze_content(
        self,
        content: str,
        query: str,
        system_prompt: str,
    ) -> str:
        """Run a general content analysis task via the LLM.

        Args:
            content: The content to analyze (page text, markdown, etc.).
            query: The user's query or analysis question.
            system_prompt: System-level instructions for the analysis.

        Returns:
            The LLM's analysis response text.
        """
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Content:\n{content}\n\nQuery:\n{query}"},
        ]
        return await self.chat(messages)
