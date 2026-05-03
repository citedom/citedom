# ABOUTME: Agent readiness evaluation — HTTP-based checks for AI-agent protocol compliance.
# ABOUTME: Measures machine-readable protocol compliance (MCP, OAuth discovery, API catalogs, etc.)

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any, Literal
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, Field

from citedom.config import get_config

logger = logging.getLogger(__name__)


class AgentReadinessCheck(BaseModel):
    """Result of a single agent-readiness check."""

    name: str
    dimension: str  # "discoverability" | "content" | "bot_access" | "api_auth_mcp" | "commerce"
    status: Literal["pass", "fail", "skip", "info"]
    detail: str = ""
    status_code: int | None = None


class AgentReadinessScore(BaseModel):
    """Aggregated agent-readiness evaluation for a site."""

    url: str
    discoverability_score: float = 0.0
    content_score: float = 0.0
    bot_access_score: float = 0.0
    api_auth_mcp_score: float = 0.0
    overall_score: float = 0.0
    checks_passed: int = 0
    checks_total: int = 0
    checks: list[AgentReadinessCheck] = []
    commerce_checks: list[AgentReadinessCheck] = []


# Known AI bot user-agent substrings
_AI_BOT_PATTERNS: list[str] = [
    "gptbot",
    "chatgpt",
    "claude-web",
    "anthropic-ai",
    "google-extended",
    "bytespider",
    "ccbot",
    "facebookexternalhit",
    "perplexity",
    "youbot",
    "ai2bot",
]


# ---------------------------------------------------------------------------
# Individual check functions
# ---------------------------------------------------------------------------


async def _check_robots_txt(client: httpx.AsyncClient, base_url: str) -> tuple[AgentReadinessCheck, str]:
    """Fetch /robots.txt. Returns (check, body_for_reuse)."""
    try:
        resp = await client.get(f"{base_url}/robots.txt")
    except httpx.HTTPError:
        return (
            AgentReadinessCheck(
                name="robots_txt",
                dimension="discoverability",
                status="fail",
                detail="Could not fetch /robots.txt",
            ),
            "",
        )

    body = resp.text
    if resp.status_code != 200:
        return (
            AgentReadinessCheck(
                name="robots_txt",
                dimension="discoverability",
                status="fail",
                detail=f"/robots.txt returned HTTP {resp.status_code}",
                status_code=resp.status_code,
            ),
            "",
        )

    ct = resp.headers.get("content-type", "")
    is_text_plain = "text/plain" in ct.lower() if ct else True
    has_user_agent = "user-agent:" in body.lower()

    if is_text_plain and has_user_agent:
        return (
            AgentReadinessCheck(
                name="robots_txt",
                dimension="discoverability",
                status="pass",
                detail="Valid robots.txt found",
                status_code=200,
            ),
            body,
        )

    return (
        AgentReadinessCheck(
            name="robots_txt",
            dimension="discoverability",
            status="fail",
            detail="robots.txt missing User-agent directive or wrong content type",
            status_code=200,
        ),
        body,
    )


async def _check_sitemap(
    client: httpx.AsyncClient,
    base_url: str,
    robots_body: str,
) -> AgentReadinessCheck:
    """Discover sitemap from robots.txt or fallback to /sitemap.xml."""
    sitemap_url: str | None = None

    # Try extracting Sitemap URL from robots.txt
    for line in robots_body.splitlines():
        stripped = line.strip()
        if stripped.lower().startswith("sitemap:"):
            sitemap_url = stripped.split(":", 1)[1].strip()
            break

    if not sitemap_url:
        sitemap_url = f"{base_url}/sitemap.xml"

    try:
        resp = await client.get(sitemap_url)
    except httpx.HTTPError:
        return AgentReadinessCheck(
            name="sitemap",
            dimension="discoverability",
            status="fail",
            detail=f"Could not fetch sitemap at {sitemap_url}",
        )

    if resp.status_code != 200:
        return AgentReadinessCheck(
            name="sitemap",
            dimension="discoverability",
            status="fail",
            detail=f"Sitemap returned HTTP {resp.status_code}",
            status_code=resp.status_code,
        )

    body = resp.text.strip()
    if "<urlset" in body or "<sitemapindex" in body:
        return AgentReadinessCheck(
            name="sitemap",
            dimension="discoverability",
            status="pass",
            detail="Valid XML sitemap found",
            status_code=200,
        )

    return AgentReadinessCheck(
        name="sitemap",
        dimension="discoverability",
        status="fail",
        detail="Sitemap response is not valid XML sitemap",
        status_code=resp.status_code,
    )


async def _check_link_headers(client: httpx.AsyncClient, base_url: str) -> AgentReadinessCheck:
    """Check for Link headers with api-catalog, service-doc, or service-desc rels."""
    try:
        resp = await client.get(base_url)
    except httpx.HTTPError:
        return AgentReadinessCheck(
            name="link_headers",
            dimension="discoverability",
            status="fail",
            detail="Could not fetch root page for Link header check",
        )

    link_headers = resp.headers.get_list("link") if hasattr(resp.headers, "get_list") else []
    if not link_headers:
        raw_link = resp.headers.get("link", "")
        link_headers = [raw_link] if raw_link else []

    target_rels = {"api-catalog", "service-doc", "service-desc"}
    for header in link_headers:
        # Parse Link header: <url>; rel="name"
        rel_match = re.search(r'rel\s*=\s*"?([^";,>]+)"?', header, re.IGNORECASE)
        if rel_match:
            rels = {r.strip().lower() for r in rel_match.group(1).split()}
            if rels & target_rels:
                matched = rels & target_rels
                return AgentReadinessCheck(
                    name="link_headers",
                    dimension="discoverability",
                    status="pass",
                    detail=f"Found Link header with rel={','.join(matched)}",
                    status_code=resp.status_code,
                )

    return AgentReadinessCheck(
        name="link_headers",
        dimension="discoverability",
        status="fail",
        detail="No relevant Link headers found (api-catalog, service-doc, service-desc)",
        status_code=resp.status_code,
    )


async def _check_markdown_negotiation(client: httpx.AsyncClient, base_url: str) -> AgentReadinessCheck:
    """Check if server responds with text/markdown when requested."""
    try:
        resp = await client.get(base_url, headers={"Accept": "text/markdown"})
    except httpx.HTTPError:
        return AgentReadinessCheck(
            name="markdown_negotiation",
            dimension="content",
            status="fail",
            detail="Could not negotiate markdown content",
        )

    ct = resp.headers.get("content-type", "").lower()
    if "text/markdown" in ct:
        return AgentReadinessCheck(
            name="markdown_negotiation",
            dimension="content",
            status="pass",
            detail="Server supports markdown content negotiation",
            status_code=resp.status_code,
        )

    return AgentReadinessCheck(
        name="markdown_negotiation",
        dimension="content",
        status="fail",
        detail=f"Content-Type is {ct or 'missing'}, not text/markdown",
        status_code=resp.status_code,
    )


async def _check_ai_bot_rules(robots_body: str) -> AgentReadinessCheck:
    """Check if robots.txt has rules for known AI bots (or wildcard fallback)."""
    lower_body = robots_body.lower()

    for pattern in _AI_BOT_PATTERNS:
        if pattern in lower_body:
            return AgentReadinessCheck(
                name="ai_bot_rules",
                dimension="bot_access",
                status="pass",
                detail=f"Found rules for AI bot matching '{pattern}'",
            )

    # Fallback: wildcard User-agent counts as pass
    for line in robots_body.splitlines():
        stripped = line.strip()
        if stripped.lower().startswith("user-agent:"):
            agent = stripped.split(":", 1)[1].strip()
            if agent == "*":
                return AgentReadinessCheck(
                    name="ai_bot_rules",
                    dimension="bot_access",
                    status="pass",
                    detail="Wildcard User-agent rules present (covers all bots)",
                )

    return AgentReadinessCheck(
        name="ai_bot_rules",
        dimension="bot_access",
        status="fail",
        detail="No AI bot or wildcard rules found in robots.txt",
    )


async def _check_content_signals(robots_body: str) -> AgentReadinessCheck:
    """Check if robots.txt has Content-Signal directives."""
    if "content-signal:" in robots_body.lower():
        return AgentReadinessCheck(
            name="content_signals",
            dimension="bot_access",
            status="pass",
            detail="Found Content-Signal directive in robots.txt",
        )

    return AgentReadinessCheck(
        name="content_signals",
        dimension="bot_access",
        status="fail",
        detail="No Content-Signal directives in robots.txt",
    )


async def _check_web_bot_auth(client: httpx.AsyncClient, base_url: str) -> AgentReadinessCheck:
    """Check for HTTP Message Signatures directory (informational)."""
    try:
        resp = await client.get(f"{base_url}/.well-known/http-message-signatures-directory")
    except httpx.HTTPError:
        return AgentReadinessCheck(
            name="web_bot_auth",
            dimension="bot_access",
            status="info",
            detail="Could not reach HTTP message signatures directory",
        )

    if resp.status_code == 200:
        return AgentReadinessCheck(
            name="web_bot_auth",
            dimension="bot_access",
            status="info",
            detail="HTTP message signatures directory found",
            status_code=200,
        )

    return AgentReadinessCheck(
        name="web_bot_auth",
        dimension="bot_access",
        status="info",
        detail="HTTP message signatures directory not found",
        status_code=resp.status_code,
    )


async def _check_wellknown_json(
    client: httpx.AsyncClient,
    base_url: str,
    path: str,
    name: str,
    dimension: str,
    detail_pass: str,
    detail_fail: str,
    *,
    accept: str | None = None,
    validate_fn: Any = None,
) -> AgentReadinessCheck:
    """Generic helper for .well-known JSON endpoint checks."""
    headers = {}
    if accept:
        headers["Accept"] = accept

    try:
        resp = await client.get(f"{base_url}{path}", headers=headers or None)
    except httpx.HTTPError:
        return AgentReadinessCheck(
            name=name,
            dimension=dimension,
            status="fail",
            detail=f"Could not reach {path}",
        )

    if resp.status_code != 200:
        return AgentReadinessCheck(
            name=name,
            dimension=dimension,
            status="fail",
            detail=detail_fail,
            status_code=resp.status_code,
        )

    if validate_fn:
        try:
            data = resp.json()
            if validate_fn(data):
                return AgentReadinessCheck(
                    name=name,
                    dimension=dimension,
                    status="pass",
                    detail=detail_pass,
                    status_code=200,
                )
            return AgentReadinessCheck(
                name=name,
                dimension=dimension,
                status="fail",
                detail=detail_fail,
                status_code=200,
            )
        except Exception:
            return AgentReadinessCheck(
                name=name,
                dimension=dimension,
                status="fail",
                detail="Response is not valid JSON or failed validation",
                status_code=200,
            )

    # Just check for valid JSON
    try:
        resp.json()
    except Exception:
        return AgentReadinessCheck(
            name=name,
            dimension=dimension,
            status="fail",
            detail="Response is not valid JSON",
            status_code=200,
        )

    return AgentReadinessCheck(
        name=name,
        dimension=dimension,
        status="pass",
        detail=detail_pass,
        status_code=200,
    )


async def _check_api_catalog(client: httpx.AsyncClient, base_url: str) -> AgentReadinessCheck:
    """Check /.well-known/api-catalog."""
    return await _check_wellknown_json(
        client, base_url,
        "/.well-known/api-catalog",
        "api_catalog",
        "api_auth_mcp",
        "Valid API catalog found (application/linkset+json)",
        "API catalog not found",
        accept="application/linkset+json",
    )


async def _check_oauth_discovery(client: httpx.AsyncClient, base_url: str) -> AgentReadinessCheck:
    """Check OAuth authorization server discovery."""
    for path in ["/.well-known/oauth-authorization-server", "/.well-known/openid-configuration"]:
        try:
            resp = await client.get(f"{base_url}{path}")
        except httpx.HTTPError:
            continue

        if resp.status_code == 200:
            try:
                data = resp.json()
                if "issuer" in data:
                    return AgentReadinessCheck(
                        name="oauth_discovery",
                        dimension="api_auth_mcp",
                        status="pass",
                        detail=f"OAuth discovery found at {path}",
                        status_code=200,
                    )
            except Exception:
                pass

    return AgentReadinessCheck(
        name="oauth_discovery",
        dimension="api_auth_mcp",
        status="fail",
        detail="No OAuth discovery endpoint found",
    )


async def _check_oauth_protected_resource(client: httpx.AsyncClient, base_url: str) -> AgentReadinessCheck:
    """Check /.well-known/oauth-protected-resource."""
    return await _check_wellknown_json(
        client, base_url,
        "/.well-known/oauth-protected-resource",
        "oauth_protected_resource",
        "api_auth_mcp",
        "OAuth protected resource metadata found",
        "OAuth protected resource metadata not found",
        validate_fn=lambda d: "resource" in d,
    )


async def _check_mcp_server_card(client: httpx.AsyncClient, base_url: str) -> AgentReadinessCheck:
    """Check /.well-known/mcp/server-card.json."""
    return await _check_wellknown_json(
        client, base_url,
        "/.well-known/mcp/server-card.json",
        "mcp_server_card",
        "api_auth_mcp",
        "MCP server card found",
        "MCP server card not found",
    )


async def _check_agent_skills_index(client: httpx.AsyncClient, base_url: str) -> AgentReadinessCheck:
    """Check /.well-known/agent-skills/index.json."""
    return await _check_wellknown_json(
        client, base_url,
        "/.well-known/agent-skills/index.json",
        "agent_skills_index",
        "api_auth_mcp",
        "Agent skills index found",
        "Agent skills index not found",
    )


def _check_webmcp() -> AgentReadinessCheck:
    """WebMCP requires browser JS — always fail (can't detect via HTTP)."""
    return AgentReadinessCheck(
        name="webmcp",
        dimension="api_auth_mcp",
        status="fail",
        detail="No WebMCP tools detected (requires browser JS execution)",
    )


# ---------------------------------------------------------------------------
# Commerce checks (informational, not scored)
# ---------------------------------------------------------------------------

_COMMERCE_CHECKS = [
    ("/.well-known/x402", "x402_protocol", "x402 protocol found", "x402 protocol not found"),
    ("/.well-known/mpp.json", "mpp", "MPP found", "MPP not found"),
    ("/.well-known/ucp", "universal_commerce", "Universal commerce protocol found", "Universal commerce protocol not found"),
    ("/.well-known/acp.json", "acp", "ACP found", "ACP not found"),
]


async def _run_commerce_checks(client: httpx.AsyncClient, base_url: str) -> list[AgentReadinessCheck]:
    """Run informational commerce protocol checks."""

    async def _check_one(path: str, name: str, pass_msg: str, fail_msg: str) -> AgentReadinessCheck:
        try:
            resp = await client.get(f"{base_url}{path}")
        except httpx.HTTPError:
            return AgentReadinessCheck(name=name, dimension="commerce", status="info", detail=fail_msg)
        if resp.status_code == 200:
            return AgentReadinessCheck(
                name=name, dimension="commerce", status="info", detail=pass_msg, status_code=200,
            )
        return AgentReadinessCheck(
            name=name, dimension="commerce", status="info", detail=fail_msg, status_code=resp.status_code,
        )

    coros = [_check_one(*args) for args in _COMMERCE_CHECKS]
    return list(await asyncio.gather(*coros))


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------


def _dimension_score(checks: list[AgentReadinessCheck]) -> float:
    """Compute a 0-1 score for a list of scored checks (pass=1, fail=0, skip excluded)."""
    scored = [c for c in checks if c.status in ("pass", "fail")]
    if not scored:
        return 0.0
    passed = sum(1 for c in scored if c.status == "pass")
    return round(passed / len(scored), 2)




# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


async def evaluate_agent_readiness(base_url: str) -> AgentReadinessScore:
    """Run all agent-readiness checks against *base_url*.

    Args:
        base_url: The site root URL (e.g. "https://example.com").

    Returns:
        An AgentReadinessScore with all check results and computed scores.
    """
    cfg = get_config().agent_readiness
    skip_set = set(cfg.skip_checks)
    timeout = cfg.http_timeout

    parsed = urlparse(base_url)
    base_url = f"{parsed.scheme}://{parsed.netloc}"

    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        # Dimension 1: Discoverability (sequential — sitemap depends on robots.txt)
        robots_check, robots_body = await _check_robots_txt(client, base_url)
        discoverability_checks = [robots_check]

        if "sitemap" not in skip_set:
            discoverability_checks.append(await _check_sitemap(client, base_url, robots_body))
        if "link_headers" not in skip_set:
            discoverability_checks.append(await _check_link_headers(client, base_url))

        # Dimension 2: Content
        content_checks: list[AgentReadinessCheck] = []
        if "markdown_negotiation" not in skip_set:
            content_checks.append(await _check_markdown_negotiation(client, base_url))

        # Dimension 3: Bot access (reuses robots.txt body)
        bot_checks: list[AgentReadinessCheck] = []
        if "ai_bot_rules" not in skip_set:
            bot_checks.append(await _check_ai_bot_rules(robots_body))
        if "content_signals" not in skip_set:
            bot_checks.append(await _check_content_signals(robots_body))
        if "web_bot_auth" not in skip_set:
            bot_checks.append(await _check_web_bot_auth(client, base_url))

        # Dimension 4: API / Auth / MCP (parallel)
        api_checks_coros: list = []
        if "api_catalog" not in skip_set:
            api_checks_coros.append(_check_api_catalog(client, base_url))
        if "oauth_discovery" not in skip_set:
            api_checks_coros.append(_check_oauth_discovery(client, base_url))
        if "oauth_protected_resource" not in skip_set:
            api_checks_coros.append(_check_oauth_protected_resource(client, base_url))
        if "mcp_server_card" not in skip_set:
            api_checks_coros.append(_check_mcp_server_card(client, base_url))
        if "agent_skills_index" not in skip_set:
            api_checks_coros.append(_check_agent_skills_index(client, base_url))

        api_checks = list(await asyncio.gather(*api_checks_coros)) if api_checks_coros else []
        # webmcp always fails — requires browser JS (matches Cloudflare behavior)
        if "webmcp" not in skip_set:
            api_checks.append(_check_webmcp())

        # Commerce checks (informational)
        commerce_checks: list[AgentReadinessCheck] = []
        if cfg.include_commerce:
            commerce_checks = await _run_commerce_checks(client, base_url)

    # Compute dimension scores (for display)
    disc_score = _dimension_score(discoverability_checks)
    cont_score = _dimension_score(content_checks)
    bot_score = _dimension_score(bot_checks)
    api_score = _dimension_score(api_checks)

    all_scored = discoverability_checks + content_checks + bot_checks + api_checks
    checks_passed = sum(1 for c in all_scored if c.status == "pass")
    checks_total = len(all_scored)
    overall = round(checks_passed / checks_total, 2) if checks_total else 0.0

    return AgentReadinessScore(
        url=base_url,
        discoverability_score=disc_score,
        content_score=cont_score,
        bot_access_score=bot_score,
        api_auth_mcp_score=api_score,
        overall_score=overall,
        checks_passed=checks_passed,
        checks_total=checks_total,
        checks=all_scored,
        commerce_checks=commerce_checks,
    )
