# ABOUTME: Tests for agent readiness evaluation module.

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from citedom.agent_readiness import (
    AgentReadinessCheck,
    AgentReadinessScore,
    _check_ai_bot_rules,
    _check_api_catalog,
    _check_content_signals,
    _check_link_headers,
    _check_markdown_negotiation,
    _check_mcp_server_card,
    _check_oauth_discovery,
    _check_oauth_protected_resource,
    _check_robots_txt,
    _check_sitemap,
    _check_web_bot_auth,
    _check_webmcp,
    _dimension_score,
    evaluate_agent_readiness,
)
from citedom.config import load_config, reset_config


# ---------------------------------------------------------------------------
# Fixtures & helpers
# ---------------------------------------------------------------------------


def _mock_response(
    status_code: int = 200,
    text: str = "",
    headers: dict[str, str] | None = None,
    json_data: Any = None,
) -> httpx.Response:
    """Create a mock httpx.Response."""
    resp = MagicMock(spec=httpx.Response)
    resp.status_code = status_code
    resp.text = text
    resp.headers = httpx.Headers(headers or {})
    resp.json = MagicMock(return_value=json_data or {})
    return resp


def _make_client(responses: dict[str, httpx.Response]) -> AsyncMock:
    """Create a mock AsyncClient that returns mapped responses by URL path."""

    async def _get(url: str, **kwargs: Any) -> httpx.Response:
        for key, resp in responses.items():
            if key in url:
                return resp
        return _mock_response(404)

    client = AsyncMock()
    client.get = AsyncMock(side_effect=_get)
    return client


ROBOTS_TXT_BODY = """User-agent: *
Allow: /

User-agent: GPTBot
Disallow: /private/

Sitemap: https://example.com/sitemap.xml
"""

ROBOTS_TXT_NO_AI = """User-agent: *
Allow: /

Sitemap: https://example.com/sitemap.xml
"""

SITEMAP_XML = '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://example.com/</loc></url></urlset>'


# ---------------------------------------------------------------------------
# Per-check unit tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_check_robots_txt_pass():
    client = _make_client({"/robots.txt": _mock_response(200, ROBOTS_TXT_BODY, {"content-type": "text/plain"})})
    check, body = await _check_robots_txt(client, "https://example.com")
    assert check.status == "pass"
    assert check.name == "robots_txt"
    assert "User-agent:" in body


@pytest.mark.asyncio
async def test_check_robots_txt_fail_no_user_agent():
    client = _make_client({"/robots.txt": _mock_response(200, "just some text", {"content-type": "text/plain"})})
    check, body = await _check_robots_txt(client, "https://example.com")
    assert check.status == "fail"


@pytest.mark.asyncio
async def test_check_robots_txt_fail_404():
    client = _make_client({"/robots.txt": _mock_response(404)})
    check, body = await _check_robots_txt(client, "https://example.com")
    assert check.status == "fail"
    assert body == ""


@pytest.mark.asyncio
async def test_check_robots_txt_network_error():
    client = AsyncMock()
    client.get = AsyncMock(side_effect=httpx.ConnectError("refused"))
    check, body = await _check_robots_txt(client, "https://example.com")
    assert check.status == "fail"


@pytest.mark.asyncio
async def test_check_sitemap_pass_from_robots():
    client = _make_client({
        "/sitemap.xml": _mock_response(200, SITEMAP_XML),
    })
    check = await _check_sitemap(client, "https://example.com", ROBOTS_TXT_BODY)
    assert check.status == "pass"


@pytest.mark.asyncio
async def test_check_sitemap_pass_fallback():
    client = _make_client({
        "/sitemap.xml": _mock_response(200, SITEMAP_XML),
    })
    check = await _check_sitemap(client, "https://example.com", "")
    assert check.status == "pass"


@pytest.mark.asyncio
async def test_check_sitemap_fail_not_xml():
    client = _make_client({
        "/sitemap.xml": _mock_response(200, "<html>not a sitemap</html>"),
    })
    check = await _check_sitemap(client, "https://example.com", "")
    assert check.status == "fail"


@pytest.mark.asyncio
async def test_check_link_headers_pass():
    resp = _mock_response(200, "<html></html>", {"link": '</api>; rel="api-catalog"'})
    client = AsyncMock()
    client.get = AsyncMock(return_value=resp)
    check = await _check_link_headers(client, "https://example.com")
    assert check.status == "pass"


@pytest.mark.asyncio
async def test_check_link_headers_fail():
    resp = _mock_response(200, "<html></html>")
    client = AsyncMock()
    client.get = AsyncMock(return_value=resp)
    check = await _check_link_headers(client, "https://example.com")
    assert check.status == "fail"


@pytest.mark.asyncio
async def test_check_markdown_negotiation_pass():
    resp = _mock_response(200, "# Hello", {"content-type": "text/markdown"})
    client = AsyncMock()
    client.get = AsyncMock(return_value=resp)
    check = await _check_markdown_negotiation(client, "https://example.com")
    assert check.status == "pass"


@pytest.mark.asyncio
async def test_check_markdown_negotiation_fail():
    resp = _mock_response(200, "<html></html>", {"content-type": "text/html"})
    client = AsyncMock()
    client.get = AsyncMock(return_value=resp)
    check = await _check_markdown_negotiation(client, "https://example.com")
    assert check.status == "fail"


@pytest.mark.asyncio
async def test_check_ai_bot_rules_pass_specific():
    check = await _check_ai_bot_rules(ROBOTS_TXT_BODY)
    assert check.status == "pass"
    assert "gptbot" in check.detail.lower()


@pytest.mark.asyncio
async def test_check_ai_bot_rules_pass_wildcard_fallback():
    """Wildcard rules count as pass when no specific AI rules exist."""
    check = await _check_ai_bot_rules(ROBOTS_TXT_NO_AI)
    assert check.status == "pass"
    assert "wildcard" in check.detail.lower()


@pytest.mark.asyncio
async def test_check_ai_bot_rules_fail():
    check = await _check_ai_bot_rules("")
    assert check.status == "fail"


@pytest.mark.asyncio
async def test_check_content_signals_pass():
    body = "Content-Signal: stats"
    check = await _check_content_signals(body)
    assert check.status == "pass"


@pytest.mark.asyncio
async def test_check_content_signals_fail():
    check = await _check_content_signals(ROBOTS_TXT_BODY)
    assert check.status == "fail"


@pytest.mark.asyncio
async def test_check_web_bot_auth_info_found():
    resp = _mock_response(200)
    client = AsyncMock()
    client.get = AsyncMock(return_value=resp)
    check = await _check_web_bot_auth(client, "https://example.com")
    assert check.status == "info"
    assert "found" in check.detail


@pytest.mark.asyncio
async def test_check_web_bot_auth_info_not_found():
    resp = _mock_response(404)
    client = AsyncMock()
    client.get = AsyncMock(return_value=resp)
    check = await _check_web_bot_auth(client, "https://example.com")
    assert check.status == "info"
    assert "not found" in check.detail


@pytest.mark.asyncio
async def test_check_api_catalog_pass():
    resp = _mock_response(200, "{}", {"content-type": "application/linkset+json"}, json_data={"links": []})
    client = AsyncMock()
    client.get = AsyncMock(return_value=resp)
    check = await _check_api_catalog(client, "https://example.com")
    assert check.status == "pass"


@pytest.mark.asyncio
async def test_check_api_catalog_fail():
    resp = _mock_response(404)
    client = AsyncMock()
    client.get = AsyncMock(return_value=resp)
    check = await _check_api_catalog(client, "https://example.com")
    assert check.status == "fail"


@pytest.mark.asyncio
async def test_check_oauth_discovery_pass():
    resp = _mock_response(200, json_data={"issuer": "https://example.com"})
    client = AsyncMock()
    client.get = AsyncMock(return_value=resp)
    check = await _check_oauth_discovery(client, "https://example.com")
    assert check.status == "pass"


@pytest.mark.asyncio
async def test_check_oauth_discovery_fail():
    resp = _mock_response(404)
    client = AsyncMock()
    client.get = AsyncMock(return_value=resp)
    check = await _check_oauth_discovery(client, "https://example.com")
    assert check.status == "fail"


@pytest.mark.asyncio
async def test_check_oauth_protected_resource_pass():
    resp = _mock_response(200, json_data={"resource": "https://api.example.com"})
    client = AsyncMock()
    client.get = AsyncMock(return_value=resp)
    check = await _check_oauth_protected_resource(client, "https://example.com")
    assert check.status == "pass"


@pytest.mark.asyncio
async def test_check_oauth_protected_resource_fail_no_resource():
    resp = _mock_response(200, json_data={"other": "data"})
    client = AsyncMock()
    client.get = AsyncMock(return_value=resp)
    check = await _check_oauth_protected_resource(client, "https://example.com")
    assert check.status == "fail"


@pytest.mark.asyncio
async def test_check_mcp_server_card_pass():
    resp = _mock_response(200, json_data={"name": "test-server"})
    client = AsyncMock()
    client.get = AsyncMock(return_value=resp)
    check = await _check_mcp_server_card(client, "https://example.com")
    assert check.status == "pass"


def test_check_webmcp_always_fail():
    check = _check_webmcp()
    assert check.status == "fail"
    assert check.name == "webmcp"


# ---------------------------------------------------------------------------
# Scoring tests
# ---------------------------------------------------------------------------


def test_dimension_score_all_pass():
    checks = [
        AgentReadinessCheck(name="a", dimension="test", status="pass"),
        AgentReadinessCheck(name="b", dimension="test", status="pass"),
    ]
    assert _dimension_score(checks) == 1.0


def test_dimension_score_mixed():
    checks = [
        AgentReadinessCheck(name="a", dimension="test", status="pass"),
        AgentReadinessCheck(name="b", dimension="test", status="fail"),
    ]
    assert _dimension_score(checks) == 0.5


def test_dimension_score_info_excluded():
    checks = [
        AgentReadinessCheck(name="a", dimension="test", status="pass"),
        AgentReadinessCheck(name="b", dimension="test", status="info"),
    ]
    assert _dimension_score(checks) == 1.0


# ---------------------------------------------------------------------------
# Config integration tests
# ---------------------------------------------------------------------------


def test_config_loads_agent_readiness():
    reset_config()
    cfg = load_config()
    assert cfg.agent_readiness.enabled is True
    assert cfg.agent_readiness.http_timeout == 10


def test_config_agent_readiness_defaults():
    from citedom.config import AgentReadinessConfig
    cfg = AgentReadinessConfig()
    assert cfg.enabled is True
    assert cfg.include_commerce is True
    assert cfg.http_timeout == 10


# ---------------------------------------------------------------------------
# Integration test — evaluate_agent_readiness with mocked HTTP
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_evaluate_agent_readiness_full():
    """Full integration with mixed mock responses."""

    def _mock_get(url: str, **kwargs: Any) -> httpx.Response:
        if "robots.txt" in url:
            return _mock_response(200, ROBOTS_TXT_BODY, {"content-type": "text/plain"})
        if "sitemap.xml" in url:
            return _mock_response(200, SITEMAP_XML)
        if "/.well-known/oauth-authorization-server" in url:
            return _mock_response(200, json_data={"issuer": "https://example.com"})
        if "/.well-known/mcp/server-card.json" in url:
            return _mock_response(200, json_data={"name": "test"})
        # Everything else 404
        return _mock_response(404)

    mock_client = AsyncMock()
    mock_client.get = AsyncMock(side_effect=_mock_get)
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)

    with patch("citedom.agent_readiness.httpx.AsyncClient", return_value=mock_client):
        reset_config()
        result = await evaluate_agent_readiness("https://example.com")

    assert isinstance(result, AgentReadinessScore)
    assert result.url == "https://example.com"
    assert result.overall_score > 0.0
    assert result.checks_total > 0
    assert result.checks_passed > 0

    # Check specific passes
    names_passed = {c.name for c in result.checks if c.status == "pass"}
    assert "robots_txt" in names_passed
    assert "sitemap" in names_passed
    assert "oauth_discovery" in names_passed

    # Check specific fails
    names_failed = {c.name for c in result.checks if c.status == "fail"}
    assert "markdown_negotiation" in names_failed

    # webmcp should always be a scored fail
    assert "webmcp" in names_failed


@pytest.mark.asyncio
async def test_evaluate_agent_readiness_overall_is_pass_ratio():
    """Overall score = checks_passed / checks_total (simple ratio)."""

    def _mock_get(url: str, **kwargs: Any) -> httpx.Response:
        if "robots.txt" in url:
            return _mock_response(200, ROBOTS_TXT_NO_AI, {"content-type": "text/plain"})
        if "sitemap.xml" in url:
            return _mock_response(200, SITEMAP_XML)
        return _mock_response(404)

    mock_client = AsyncMock()
    mock_client.get = AsyncMock(side_effect=_mock_get)
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)

    with patch("citedom.agent_readiness.httpx.AsyncClient", return_value=mock_client):
        reset_config()
        result = await evaluate_agent_readiness("https://example.com")

    expected = round(result.checks_passed / result.checks_total, 2)
    assert result.overall_score == expected


@pytest.mark.asyncio
async def test_evaluate_agent_readiness_commerce_included():
    """Commerce checks appear when include_commerce is true."""

    def _mock_get(url: str, **kwargs: Any) -> httpx.Response:
        if "robots.txt" in url:
            return _mock_response(200, "User-agent: *\nAllow: /", {"content-type": "text/plain"})
        if "/.well-known/x402" in url:
            return _mock_response(200, json_data={})
        return _mock_response(404)

    mock_client = AsyncMock()
    mock_client.get = AsyncMock(side_effect=_mock_get)
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)

    with patch("citedom.agent_readiness.httpx.AsyncClient", return_value=mock_client):
        reset_config()
        result = await evaluate_agent_readiness("https://example.com")

    commerce_names = {c.name for c in result.commerce_checks}
    assert "x402_protocol" in commerce_names
    assert "mpp" in commerce_names
