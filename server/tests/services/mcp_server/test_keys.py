"""Access keys of the MCP server (services/mcp_server/keys.py): a key is shown
once and only its hash is kept, it acts as the owner that made it, a removed
key is refused, and names and counts are bounded."""

from __future__ import annotations

import hashlib

import pytest
from sqlmodel import select

from services.mcp_server import keys as keys_module
from services.mcp_server.config import keys_setting
from services.mcp_server.keys import KEY_PREFIX, AccessKeyError, AccessKeyStore, McpAccessKey


def _settings(monkeypatch, **changed):
    real = {name: keys_setting(name) for name in ("max_per_owner", "name_max_chars", "last_used_resolution_s")}
    monkeypatch.setattr(keys_module, "keys_setting", lambda name: {**real, **changed}[name])


async def test_a_key_is_shown_once_and_kept_only_as_a_hash(database):
    store = AccessKeyStore(database)
    listed, key = await store.create("alice", "  Claude   Desktop ")
    assert key.startswith(KEY_PREFIX) and len(key) > 40
    assert listed["name"] == "Claude Desktop"
    assert listed["shown"] == key[: len(KEY_PREFIX) + 6]
    assert listed["last_used_at"] is None and listed["created_at"]
    assert set(listed) == {"id", "name", "shown", "created_at", "last_used_at"}
    assert await store.list("alice") == [listed]

    async with database.get_session() as session:
        row = (await session.execute(select(McpAccessKey))).scalars().one()
    assert row.key_hash == hashlib.sha256(key.encode()).hexdigest()
    assert all(key not in str(value) for value in row.model_dump().values())


async def test_a_key_acts_as_the_owner_that_made_it(database):
    store = AccessKeyStore(database)
    listed, key = await store.create("alice", "Claude")
    found = await store.verify(key)
    assert (found.id, found.owner_id, found.name) == (listed["id"], "alice", "Claude")
    assert (await store.list("alice"))[0]["last_used_at"] is not None
    assert await store.list("bob") == []
    for wrong in (None, 7, "", KEY_PREFIX, key + "x", key[len(KEY_PREFIX) :], f"Bearer {key}", key.upper()):
        assert await store.verify(wrong) is None


async def test_a_removed_key_is_refused(database):
    store = AccessKeyStore(database)
    listed, key = await store.create("alice", "Claude")
    # Only the owner that made it removes it.
    assert await store.remove("bob", listed["id"]) is False
    assert await store.verify(key) is not None
    assert await store.remove("alice", listed["id"]) is True
    assert await store.verify(key) is None
    assert await store.list("alice") == []
    assert await store.remove("alice", listed["id"]) is False


async def test_names_and_counts_are_bounded(database, monkeypatch):
    store = AccessKeyStore(database)
    for bad in ("", "   ", None, "x" * (keys_setting("name_max_chars") + 1), "a\x00b"):
        with pytest.raises(AccessKeyError):
            await store.create("alice", bad)
    await store.create("alice", "Claude")
    with pytest.raises(AccessKeyError, match="already have a key named"):
        await store.create("alice", "claude")
    # Another owner's names are their own.
    await store.create("bob", "Claude")

    _settings(monkeypatch, max_per_owner=2)
    await store.create("alice", "Cursor")
    with pytest.raises(AccessKeyError, match="the most there can be"):
        await store.create("alice", "Codex")
    assert [row["name"] for row in await store.list("alice")] == ["Claude", "Cursor"]


async def test_a_keys_last_use_is_written_at_most_once_per_resolution(database, monkeypatch):
    store = AccessKeyStore(database)
    _, key = await store.create("alice", "Claude")
    await store.verify(key)
    first = (await store.list("alice"))[0]["last_used_at"]
    await store.verify(key)
    assert (await store.list("alice"))[0]["last_used_at"] == first

    _settings(monkeypatch, last_used_resolution_s=0)
    await store.verify(key)
    assert (await store.list("alice"))[0]["last_used_at"] > first
