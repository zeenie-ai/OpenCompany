"""The MCP server outside products connect to, to talk to the owner's employees.

Claude, ChatGPT, Cursor and other MCP clients reach it at ``MCP_PATH``. A
connected product can list the owner's employees, send one a message (it
lands in that employee's Talk thread as the owner's message, labelled with
the product's name), wait for the answer and read the recent conversation.
It can decide no approval, manage no employee and call no app.

This is OpenCompany as an MCP *server*. The other two MCP surfaces are
separate: custom connectors (``nodes/mcp/``), where OpenCompany is the
client of someone else's server, and ``/mcp/ide``
(``services/cli_agent/mcp_server.py``), which only the CLI agents
OpenCompany itself starts may call.

- ``config``: the settings in ``config/mcp_server.json``.
- ``keys``: the access keys a product presents.
- ``tools``: what a product can do, as plain functions.
- ``handlers``: the Settings panel's commands for the keys.

docs-internal/mcp_server.md has the contract. This package never imports
``nodes/``.

Side-effect import (from main.py) registers the Settings commands, and the
endpoint's path as one that authenticates each request itself: the cookie
gate lets it through, and the endpoint refuses a request without a key.
"""

from __future__ import annotations

from services.ws_handler_registry import register_public_ingress_path as _register_public_ingress_path
from services.ws_handler_registry import register_ws_handlers as _register_ws_handlers

from .handlers import WS_HANDLERS as _WS_HANDLERS

#: Where the endpoint is served: what a product is given as the server's URL.
MCP_PATH = "/mcp"

_register_ws_handlers(_WS_HANDLERS)
_register_public_ingress_path(MCP_PATH, name="mcp_server")

__all__ = ["MCP_PATH"]
