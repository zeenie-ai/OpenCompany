"""How httpRequest fails: as the plugin contract says, never as a bug.

A dead target (dev server not yet started) used to raise raw
``httpx.ConnectError`` and log a full double traceback; the NodeUserError
contract is one WARN line plus a structured envelope the agent can act on.

An answer with an error status used to raise a bare ``RuntimeError``, which
carries no status. So a server's 502 was logged at ERROR with a traceback, as
an OpenCompany bug, and Temporal never ran the GET again. Now a refusal that
clears by itself (408, 429, 5xx) escapes as ``httpx.HTTPStatusError`` with
the response, which the framework reports as transient (RFC-0004 Q9): one
WARN line, and a retry under the node's policy for a call safe to repeat.
Any other 4xx answers the request as it was made: a ``NodeUserError``.
"""

from __future__ import annotations

from typing import Any, Dict
from unittest.mock import MagicMock

import httpx
import pytest

from nodes.utility.http_request import HttpRequestNode, HttpRequestParams
from services.plugin import NodeContext, NodeUserError
from services.plugin.base import TRANSIENT_FAILURES_KEY, log_excerpt

URL = "http://localhost:5173/forecast"
NODE_ID = "wf:httpRequest:1"
BAD_GATEWAY = "<html><head><title>502 Bad Gateway</title></head></html>"


async def test_connect_error_surfaces_as_node_user_error(monkeypatch) -> None:
    async def refuse(self, *args, **kwargs):
        raise httpx.ConnectError("All connection attempts failed")

    monkeypatch.setattr(httpx.AsyncClient, "request", refuse)
    ctx = NodeContext(node_id="h1", node_type="httpRequest")
    with pytest.raises(NodeUserError) as excinfo:
        await HttpRequestNode().request(ctx, HttpRequestParams(method="GET", url="http://localhost:5173"))
    assert "localhost:5173" in str(excinfo.value)


async def test_timeout_surfaces_as_node_user_error(monkeypatch) -> None:
    async def stall(self, *args, **kwargs):
        raise httpx.ConnectTimeout("timed out")

    monkeypatch.setattr(httpx.AsyncClient, "request", stall)
    ctx = NodeContext(node_id="h1", node_type="httpRequest")
    with pytest.raises(NodeUserError) as excinfo:
        await HttpRequestNode().request(ctx, HttpRequestParams(method="GET", url="http://localhost:5173", timeout=2))
    assert "timed out" in str(excinfo.value)


def answering(status: int, **response: Any):
    """A client whose every request is answered with ``status``; ``response``
    holds the rest of the answer (headers, text, json)."""

    async def answer(self, method, url, **kwargs):
        return httpx.Response(status, request=httpx.Request(method, url), **response)

    return answer


async def run(harness, monkeypatch, params: Dict[str, Any]):
    """One run of the node through the executor, as the activity wrapper runs
    it: with a place to report a failure that clears by itself, and a logger
    of its own."""
    logger = MagicMock()
    monkeypatch.setattr("services.plugin.base.logger", logger)
    reports: Dict[str, Any] = {}
    context = harness.build_context(extra={TRANSIENT_FAILURES_KEY: reports})
    result = await harness.execute("httpRequest", params, node_id=NODE_ID, context=context)
    return result, reports, logger


@pytest.mark.parametrize("status", [502, 503, 500, 408, 429])
async def test_a_refusal_that_clears_by_itself_is_reported_with_one_line(harness, monkeypatch, status):
    monkeypatch.setattr(httpx.AsyncClient, "request", answering(status, text=BAD_GATEWAY))

    result, reports, logger = await run(harness, monkeypatch, {"method": "GET", "url": URL})

    assert result["success"] is False
    assert result["error_type"] == "HTTPStatusError"
    # The model reads the status and the body, as before.
    assert result["error"] == f"HTTP {status}: {BAD_GATEWAY!r}"
    # No Retry-After header: the retry policy's backoff applies.
    assert reports == {NODE_ID: {"error_type": "HTTPStatusError", "retry_after": None}}
    logger.warning.assert_called_once()
    logger.exception.assert_not_called()


async def test_a_rate_limit_reports_the_wait_it_asked_for(harness, monkeypatch):
    monkeypatch.setattr(httpx.AsyncClient, "request", answering(429, headers={"Retry-After": "3"}, text="slow down"))

    result, reports, logger = await run(harness, monkeypatch, {"method": "GET", "url": URL})

    assert result["error"] == "HTTP 429: 'slow down'"
    assert reports == {NODE_ID: {"error_type": "HTTPStatusError", "retry_after": 3.0}}


@pytest.mark.parametrize("status", [400, 401, 403, 404, 422])
async def test_a_refusal_of_the_request_is_a_user_error(harness, monkeypatch, status):
    monkeypatch.setattr(httpx.AsyncClient, "request", answering(status, json={"error": "unknown city"}))

    result, reports, logger = await run(harness, monkeypatch, {"method": "GET", "url": URL})

    assert result["success"] is False
    assert result["error_type"] == "NodeUserError"
    assert result["error"] == f"HTTP {status}: {{'error': 'unknown city'}}"
    # Not reported: the same request is refused again.
    assert reports == {}
    logger.warning.assert_called_once()
    logger.exception.assert_not_called()


async def test_a_long_error_page_is_logged_as_an_excerpt(harness, monkeypatch):
    """A blocked page (a bot challenge) can be tens of thousands of characters.
    The model still reads all of it; the log line carries its start."""
    page = "<html>" + "challenge " * 5000 + "</html>"
    monkeypatch.setattr(httpx.AsyncClient, "request", answering(403, text=page))

    result, reports, logger = await run(harness, monkeypatch, {"method": "GET", "url": URL})

    assert result["error"] == f"HTTP 403: {page!r}"
    logged = logger.warning.call_args.args[-1]
    assert logged == log_excerpt(result["error"])
    assert logged.startswith("HTTP 403: '<html>challenge ")
    assert len(logged) < len(page) // 50


async def test_a_missing_url_is_a_user_error(harness, monkeypatch):
    result, reports, logger = await run(harness, monkeypatch, {"method": "GET", "url": ""})

    assert result["error_type"] == "NodeUserError"
    assert result["error"] == "URL is required"
    logger.exception.assert_not_called()


async def test_a_redirect_is_still_an_answer(harness, monkeypatch):
    """The client follows no redirect, and a 3xx is returned, not raised."""
    monkeypatch.setattr(httpx.AsyncClient, "request", answering(302, headers={"Location": "/elsewhere"}))

    result, reports, logger = await run(harness, monkeypatch, {"method": "GET", "url": URL})

    assert result["success"] is True
    assert result["result"]["status"] == 302
