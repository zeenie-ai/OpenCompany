"""The MCP server's settings (``config/mcp_server.json``), loaded once."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping

CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "mcp_server.json"


@lru_cache(maxsize=1)
def load_config() -> Mapping[str, Any]:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def keys_setting(name: str) -> int:
    """``keys.<name>``: a count, a length or seconds."""
    return int(load_config()["keys"][name])


def tools_setting(name: str) -> float:
    """``tools.<name>``: seconds, a count or a length."""
    return float(load_config()["tools"][name])


__all__ = ["CONFIG_PATH", "keys_setting", "load_config", "tools_setting"]
