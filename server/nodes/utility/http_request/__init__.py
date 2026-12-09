"""HTTP Request — Wave 11.C migration."""

from __future__ import annotations

from typing import Any, Dict, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from services.plugin import ActionNode, NodeContext, NodeUserError, Operation, TaskQueue


class HttpRequestParams(BaseModel):
    method: Literal["GET", "POST", "PUT", "DELETE", "PATCH"] = "GET"
    url: str = Field(..., description="Target URL.")
    headers: Dict[str, str] = Field(
        default_factory=dict,
        description="Request headers as JSON object.",
        json_schema_extra={"rows": 3},
    )
    body: Optional[Any] = Field(
        default=None,
        description="Request body (JSON object or raw string). Ignored for GET/DELETE.",
        json_schema_extra={
            "rows": 4,
            "displayOptions": {"show": {"method": ["POST", "PUT", "PATCH"]}},
        },
    )
    timeout: int = Field(default=30, ge=1, le=600, description="Timeout in seconds.")

    use_proxy: bool = Field(
        default=False,
        description="Route through residential proxy provider.",
    )
    proxy_provider: str = Field(
        default="auto",
        description="Provider name ('auto' selects by health score).",
        json_schema_extra={"displayOptions": {"show": {"use_proxy": [True]}}},
    )
    proxy_country: str = Field(
        default="",
        description="ISO country code (e.g. US, GB) for geo-targeted IP.",
        json_schema_extra={"displayOptions": {"show": {"use_proxy": [True]}}},
    )
    session_type: Literal["rotating", "sticky"] = Field(
        default="rotating",
        description="Rotating changes IPs per request; sticky holds one IP.",
        json_schema_extra={"displayOptions": {"show": {"use_proxy": [True]}}},
    )
    sticky_duration: int = Field(
        default=600,
        ge=1,
        description="Sticky session duration in seconds.",
        json_schema_extra={
            "displayOptions": {"show": {"use_proxy": [True], "session_type": ["sticky"]}},
        },
    )

    model_config = ConfigDict(extra="ignore")


class HttpRequestOutput(BaseModel):
    status: Optional[int] = None
    headers: Optional[dict] = None
    body: Optional[Any] = None

    model_config = ConfigDict(extra="allow")


class HttpRequestNode(ActionNode):
    type = "httpRequest"
    display_name = "HTTP Request"
    subtitle = "REST Call"
    group = ("utility", "tool")
    description = "Make HTTP requests to external APIs (GET, POST, PUT, DELETE, PATCH)"
    component_kind = "square"
    tool_name = "http_request"
    tool_description = "Make HTTP requests to external APIs. Specify method (GET/POST/PUT/DELETE/PATCH), url, headers (JSON object), body (JSON or string). Optional: use_proxy to route through a residential proxy with geo-targeting."
    handles = (
        {"name": "input-main", "kind": "input", "position": "left", "label": "Input", "role": "main"},
        {"name": "output-main", "kind": "output", "position": "right", "label": "Output", "role": "main"},
    )
    annotations = {"destructive": False, "readonly": False, "open_world": True}
    task_queue = TaskQueue.REST_API
    usable_as_tool = True

    Params = HttpRequestParams
    Output = HttpRequestOutput

    @Operation("request")
    async def request(self, ctx: NodeContext, params: HttpRequestParams) -> Any:
        """Inlined from handlers/http.py (Wave 11.D.3).

        Supports transparent proxy injection via ``useProxy`` — when
        enabled, the ProxyService picks a provider and returns a
        proxy URL; failures fall back to a direct request.
        """
        import json as json_module
        from core.logging import get_logger
        import httpx

        log = get_logger(__name__)
        if not params.url:
            raise NodeUserError("URL is required")
        # Before the proxy choice: a failed proxy falls back to a direct request.
        from services.netpolicy import fetch_policy, resolved_url_block_reason

        reason = await resolved_url_block_reason(params.url, fetch_policy())
        if reason:
            raise NodeUserError(f"Cannot request {params.url}: {reason}.")

        proxy_url = await _resolve_proxy_url(params.url, params.use_proxy, params.model_dump())
        log.info("[HTTP Request] Executing", node_id=ctx.node_id, method=params.method, url=params.url, proxy=bool(proxy_url))

        client_kwargs: dict = {"timeout": float(params.timeout)}
        if proxy_url:
            client_kwargs["proxy"] = proxy_url

        async with httpx.AsyncClient(**client_kwargs) as client:
            kwargs: dict = {
                "method": params.method,
                "url": params.url,
                "headers": params.headers,
            }
            body = params.body
            if params.method in ("POST", "PUT", "PATCH") and body is not None:
                if isinstance(body, str):
                    try:
                        kwargs["json"] = json_module.loads(body)
                    except json_module.JSONDecodeError:
                        kwargs["content"] = body
                else:
                    kwargs["json"] = body

            try:
                response = await client.request(**kwargs)
            except httpx.ConnectError as e:
                raise NodeUserError(f"Could not connect to {params.url} ({e}) — is the server running and the URL reachable?") from e
            except httpx.TimeoutException as e:
                raise NodeUserError(f"Request to {params.url} timed out after {params.timeout}s ({e}).") from e
            try:
                response_data = response.json()
            except Exception:
                response_data = response.text

        if response.is_error:
            message = f"HTTP {response.status_code}: {response_data!r}"
            # A refusal that clears by itself (a request timeout, a rate limit,
            # a server error) escapes with its status: the framework logs one
            # line, and on Temporal a GET, PUT or DELETE runs again (RFC-0004 Q9).
            if response.is_server_error or response.status_code in (httpx.codes.REQUEST_TIMEOUT, httpx.codes.TOO_MANY_REQUESTS):
                raise httpx.HTTPStatusError(message, request=response.request, response=response)
            # Any other refusal answers the request as it was made.
            raise NodeUserError(message)
        return {
            "status": response.status_code,
            "data": response_data,
            "headers": dict(response.headers),
            "url": str(response.url),
            "method": params.method,
            "proxied": proxy_url is not None,
        }


async def _resolve_proxy_url(url: str, use_proxy: bool, parameters: dict) -> Any:
    """Return a proxy URL if ``use_proxy`` is True and a provider is
    configured; otherwise None. Exceptions are swallowed so the
    request proceeds without a proxy."""
    from core.logging import get_logger

    if not use_proxy:
        return None
    try:
        from services.proxy.service import get_proxy_service

        svc = get_proxy_service()
        if not svc or not svc.is_enabled():
            return None
        return await svc.get_proxy_url(url, parameters)
    except Exception as e:
        get_logger(__name__).warning(
            "Proxy URL lookup failed, proceeding without proxy",
            error=str(e),
        )
        return None
