"""The Settings panel's commands for the MCP server's access keys.

- ``list_mcp_access_keys`` -> ``{keys, path}``: the caller's keys as listed
  (never a key itself), and the path of the MCP endpoint, which the app
  joins to its own address.
- ``create_mcp_access_key {name}`` -> ``{key, entry}``: the new key, readable
  this once, and its row in the list.
- ``delete_mcp_access_key {id}`` -> ``{}``: whoever holds the key is refused
  from its next request on.

Errors: ``refused`` (with ``detail``, in the owner's words) and
``not_found``. Each command acts for the socket's principal. The internal
worker socket reaches none of them: ``services/authz/ws_surface.py`` lists
what it may call.
"""

from __future__ import annotations

from typing import Any, Dict

from fastapi import WebSocket

from services.authz.ws_surface import execution_principal
from services.mcp_server.keys import AccessKeyError, AccessKeyStore
from services.plugin.ws import ws_response


def _store() -> AccessKeyStore:
    from core.container import container

    return AccessKeyStore(container.database())


@ws_response
async def handle_list_mcp_access_keys(data: Dict[str, Any], websocket: WebSocket) -> Dict[str, Any]:
    from services.mcp_server import MCP_PATH

    return {"success": True, "keys": await _store().list(execution_principal({}, websocket)), "path": MCP_PATH}


@ws_response
async def handle_create_mcp_access_key(data: Dict[str, Any], websocket: WebSocket) -> Dict[str, Any]:
    try:
        entry, key = await _store().create(execution_principal({}, websocket), data.get("name"))
    except AccessKeyError as exc:
        return {"success": False, "error": "refused", "detail": str(exc)}
    return {"success": True, "key": key, "entry": entry}


@ws_response
async def handle_delete_mcp_access_key(data: Dict[str, Any], websocket: WebSocket) -> Dict[str, Any]:
    removed = await _store().remove(execution_principal({}, websocket), str(data.get("id") or ""))
    return {"success": True} if removed else {"success": False, "error": "not_found"}


WS_HANDLERS = {
    "list_mcp_access_keys": handle_list_mcp_access_keys,
    "create_mcp_access_key": handle_create_mcp_access_key,
    "delete_mcp_access_key": handle_delete_mcp_access_key,
}

__all__ = ["WS_HANDLERS"]
