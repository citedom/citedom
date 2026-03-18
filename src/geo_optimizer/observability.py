# ABOUTME: Logfire observability configuration for AI agent tracing.
# ABOUTME: Provides tracing for LLM calls, domain classification, and analysis workflows.
from __future__ import annotations

import logging
from typing import Any

import logfire

logger = logging.getLogger(__name__)

_initialized = False


def configure_logfire() -> None:
    """Initialize Logfire for the GEO Optimizer project.

    Safe to call multiple times - will only configure once.
    """
    global _initialized
    if _initialized:
        return

    try:
        logfire.configure(
            send_to_logfire=True,
            # The token is read from .logfire/logfire_credentials.json by default
        )
        _initialized = True
        logger.info("Logfire configured successfully")
    except Exception as e:
        logger.warning("Failed to configure Logfire: %s", e)


def instrument_openai() -> None:
    """Instrument OpenAI client for LLM tracing."""
    try:
        logfire.instrument_openai()
        logger.debug("OpenAI instrumentation enabled")
    except Exception as e:
        logger.warning("Failed to instrument OpenAI: %s", e)


def instrument_httpx() -> None:
    """Instrument httpx for HTTP request tracing."""
    try:
        logfire.instrument_httpx()
        logger.debug("httpx instrumentation enabled")
    except Exception as e:
        logger.warning("Failed to instrument httpx: %s", e)


def trace_domain_classification(domain: str, category: str, weight: float, reason: str) -> None:
    """Log a domain classification trace.

    Args:
        domain: The classified domain.
        category: The assigned category.
        weight: The authority weight (0.0-1.0).
        reason: Explanation for the classification.
    """
    with logfire.span(
        "domain_classification",
        domain=domain,
        category=category,
        authority_weight=weight,
    ):
        logfire.info(
            "Classified {domain} as {category} (weight={weight})",
            domain=domain,
            category=category,
            weight=weight,
            reason=reason,
        )


def trace_llm_call(
    model: str,
    task: str,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    duration_ms: float = 0,
    success: bool = True,
    error: str | None = None,
) -> None:
    """Log an LLM API call trace.

    Args:
        model: The model used.
        task: The task type (e.g., "swot_analysis", "uniqueness_eval").
        prompt_tokens: Number of prompt tokens.
        completion_tokens: Number of completion tokens.
        duration_ms: Call duration in milliseconds.
        success: Whether the call succeeded.
        error: Error message if failed.
    """
    with logfire.span(
        "llm_call",
        model=model,
        task=task,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        duration_ms=duration_ms,
        success=success,
    ):
        if success:
            logfire.info(
                "LLM call completed: {task} using {model}",
                task=task,
                model=model,
                total_tokens=prompt_tokens + completion_tokens,
            )
        else:
            logfire.error(
                "LLM call failed: {task} using {model} - {error}",
                task=task,
                model=model,
                error=error or "Unknown error",
            )


def trace_page_analysis(url: str, score: float, pillars_passed: int) -> None:
    """Log a page analysis trace.

    Args:
        url: The analyzed page URL.
        score: The AI visibility score (0-100).
        pillars_passed: Number of GEO-16 pillars passing threshold.
    """
    with logfire.span(
        "page_analysis",
        url=url,
        visibility_score=score,
        pillars_passed=pillars_passed,
    ):
        logfire.info(
            "Analyzed {url}: score={score}, pillars={pillars}",
            url=url,
            score=score,
            pillars=pillars_passed,
        )


def trace_scrape(url: str, success: bool, status_code: int = 0, error: str | None = None) -> None:
    """Log a page scrape trace.

    Args:
        url: The scraped URL.
        success: Whether scraping succeeded.
        status_code: HTTP status code.
        error: Error message if failed.
    """
    with logfire.span(
        "scrape",
        url=url,
        success=success,
        status_code=status_code,
    ):
        if success:
            logfire.info("Scraped {url} successfully (status={status})", url=url, status=status_code)
        else:
            logfire.warn(
                "Failed to scrape {url}: {error}",
                url=url,
                error=error or "Unknown error",
            )


def trace_report_generation(pages_analyzed: int, final_score: float) -> None:
    """Log a report generation trace.

    Args:
        pages_analyzed: Number of pages analyzed.
        final_score: Final aggregate visibility score.
    """
    with logfire.span(
        "report_generation",
        pages_analyzed=pages_analyzed,
        final_score=final_score,
    ):
        logfire.info(
            "Generated report: {pages} pages, score={score}",
            pages=pages_analyzed,
            score=final_score,
        )


# Context manager for tracing spans
def trace_span(name: str, **attributes: Any) -> Any:
    """Create a traced span context manager.

    Args:
        name: Span name.
        **attributes: Additional span attributes.

    Returns:
        A context manager for the span.
    """
    return logfire.span(name, **attributes)
