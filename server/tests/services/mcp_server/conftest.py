"""Fixtures for the MCP server tests: a real database on a throwaway file, the
chat handlers on it (the chat tests' own fixtures), and the tools with waits
short enough for a test."""

from __future__ import annotations

from typing import Any, Dict

import pytest

from tests.services.chat.conftest import chat, frames, hub  # noqa: F401 - fixtures


@pytest.fixture
def database(real_database):
    """The shared real database (``tests/database_fixtures.py``)."""
    return real_database


class FakeAuth:
    """The credential service employee summaries ask what is connected."""

    async def has_valid_key(self, key, *, principal=None):
        return False

    async def get_oauth_tokens(self, provider):
        return None

    async def list_api_key_providers(self, *, principal=None):
        return []


@pytest.fixture(autouse=True)
def no_saved_endpoints(monkeypatch):
    """The OpenAI-compatible credential lists saved endpoints through the
    global auth service; give it one with none."""
    import services.plugin.deps as deps

    monkeypatch.setattr(deps, "get_auth_service", lambda: FakeAuth())


@pytest.fixture
def tool_settings(monkeypatch):
    """Set ``tools.*`` settings for a test: ``tool_settings(reply_wait_s=0.05)``."""
    import services.mcp_server.tools as tools_module
    from services.mcp_server.config import load_config

    changed: Dict[str, Any] = {"reply_wait_s": 5, "reply_poll_s": 0.01}
    real = {name: value for name, value in load_config()["tools"].items() if not name.startswith("_")}
    monkeypatch.setattr(tools_module, "tools_setting", lambda name: float({**real, **changed}[name]))

    def change(**values: Any) -> None:
        changed.update(values)

    return change


@pytest.fixture
def tools(chat, tool_settings):  # noqa: F811 - the chat fixture
    """The tools on the test database, sending through the chat handlers."""
    from services.mcp_server.tools import EmployeeTools

    return EmployeeTools(chat.database, FakeAuth())
