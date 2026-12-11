"""What a status broadcast puts on the wire.

The browser parses each frame with ``JSON.parse``, which refuses ``NaN`` and
``Infinity``. A node output can hold them (a mean over nothing, a division),
so the serializer writes ``null`` in their place.
"""

from __future__ import annotations

import json
from unittest.mock import AsyncMock

import pytest
from starlette.websockets import WebSocketState

pytestmark = pytest.mark.unit


class _Socket:
    """Hashable stand-in for a connected Starlette WebSocket."""

    client_state = WebSocketState.CONNECTED
    application_state = WebSocketState.CONNECTED

    def __init__(self):
        self.send_text = AsyncMock()


async def test_nan_and_infinity_reach_the_browser_as_null():
    from services.status_broadcaster import StatusBroadcaster

    broadcaster = StatusBroadcaster()
    socket = _Socket()
    broadcaster._connections = {socket}
    output = {"mean": float("nan"), "peak": float("inf"), "rows": [[1, [2]]]}

    await broadcaster.broadcast({"type": "node_output", "output": output})

    frame = socket.send_text.await_args.args[0]
    assert "NaN" not in frame
    assert "Infinity" not in frame
    assert json.loads(frame) == {"type": "node_output", "output": {"mean": None, "peak": None, "rows": [[1, [2]]]}}
