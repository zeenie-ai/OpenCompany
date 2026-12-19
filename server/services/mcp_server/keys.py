"""Access keys for the MCP server: what an outside product presents to talk to
the owner's employees.

The owner makes a key in Settings, names it after the product that will use
it (the name labels the messages that product sends), and is shown the key
once. Only its SHA-256 is kept: a key is 32 random bytes, so a hash is enough
to find it and nothing stored here opens anything. A key acts as the
principal that made it, so it reaches that owner's employees and no one
else's, for as long as the app would admit that principal (``app.py``).
With no key, nothing can connect.

This module owns its table, as ``services/data/mount_store.py`` does:
importing it registers the table before ``Database.startup()`` creates the
schema, and ``ensure_schema`` covers a test or a worker that imports later.
"""

from __future__ import annotations

import asyncio
import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlmodel import Field, SQLModel, select

from core.logging import get_logger
from services.mcp_server.config import keys_setting

logger = get_logger(__name__)

#: How a key starts, so one is recognisable where it is pasted or leaked.
KEY_PREFIX = "ock_"
#: How much of a key is kept in the clear, to tell keys apart in the list.
_SHOWN_CHARS = len(KEY_PREFIX) + 6


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _aware(moment: Optional[datetime]) -> Optional[datetime]:
    """SQLite gives a stored time back without its UTC zone."""
    if moment is None:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


class McpAccessKey(SQLModel, table=True):
    """One access key: who made it, what it is called, and its hash."""

    __tablename__ = "mcp_access_keys"

    id: str = Field(primary_key=True, max_length=40)
    user_id: str = Field(index=True, max_length=255)
    name: str = Field(max_length=255)
    shown: str = Field(max_length=32)
    key_hash: str = Field(index=True, unique=True, max_length=64)
    created_at: datetime = Field(default_factory=_utcnow)
    last_used_at: Optional[datetime] = Field(default=None)


class AccessKeyError(ValueError):
    """Why a key could not be made, in words for the owner."""


@dataclass(frozen=True)
class AccessKey:
    """A key that was presented and found: who it acts as, and the name of
    the product that holds it."""

    id: str
    owner_id: str
    name: str


def _public(row: McpAccessKey) -> Dict[str, Any]:
    """A key as the owner sees it in the list: never the key or its hash."""
    created = _aware(row.created_at)
    used = _aware(row.last_used_at)
    return {
        "id": row.id,
        "name": row.name,
        "shown": row.shown,
        "created_at": created.isoformat() if created else None,
        "last_used_at": used.isoformat() if used else None,
    }


def _clean_name(name: Any) -> str:
    text = " ".join(str(name or "").split())
    if not text:
        raise AccessKeyError("Give the key a name, such as the product that will use it.")
    if len(text) > keys_setting("name_max_chars"):
        raise AccessKeyError(f"Keep the name to {keys_setting('name_max_chars')} characters.")
    if any(not character.isprintable() for character in text):
        raise AccessKeyError("The name can't hold control characters.")
    return text


class AccessKeyStore:
    """Making, listing, removing and checking access keys."""

    _schema_lock = asyncio.Lock()
    _initialized_engines: set = set()

    def __init__(self, database: Any) -> None:
        self.database = database

    async def ensure_schema(self) -> None:
        engine = getattr(self.database, "engine", None)
        if engine is None:
            raise RuntimeError("Database is not initialized")
        if engine in self._initialized_engines:
            return
        async with self._schema_lock:
            if engine in self._initialized_engines:
                return
            async with engine.begin() as connection:
                await connection.run_sync(lambda sync_connection: McpAccessKey.__table__.create(sync_connection, checkfirst=True))
            self._initialized_engines.add(engine)

    async def create(self, owner_id: str, name: Any) -> Tuple[Dict[str, Any], str]:
        """Make a key for ``owner_id``. Returns it as listed, and the key
        itself, which is never readable again."""
        await self.ensure_schema()
        label = _clean_name(name)
        key = KEY_PREFIX + secrets.token_urlsafe(32)
        # The count and the name are checked and the key written as one
        # write, so two keys made at once cannot both pass.
        async with self.database.reserved_session() as session:
            held = (await session.execute(select(McpAccessKey).where(McpAccessKey.user_id == owner_id))).scalars().all()
            if len(held) >= keys_setting("max_per_owner"):
                raise AccessKeyError(f"You have {len(held)} keys, the most there can be. Remove one you no longer use.")
            if any(row.name.casefold() == label.casefold() for row in held):
                raise AccessKeyError(f"You already have a key named {label}. Give this one another name.")
            row = McpAccessKey(id=f"mk_{secrets.token_hex(8)}", user_id=owner_id, name=label, shown=key[:_SHOWN_CHARS], key_hash=_hash(key))
            session.add(row)
            await session.commit()
            await session.refresh(row)
        logger.info("MCP access key made", key_id=row.id)
        return _public(row), key

    async def list(self, owner_id: str) -> List[Dict[str, Any]]:
        """``owner_id``'s keys, oldest first."""
        await self.ensure_schema()
        async with self.database.get_session() as session:
            result = await session.execute(
                select(McpAccessKey).where(McpAccessKey.user_id == owner_id).order_by(McpAccessKey.created_at, McpAccessKey.id)
            )
            return [_public(row) for row in result.scalars().all()]

    async def remove(self, owner_id: str, key_id: str) -> bool:
        """Remove one of ``owner_id``'s keys; whoever holds it is refused
        from its next request on. False when it is not theirs."""
        await self.ensure_schema()
        async with self.database.get_session() as session:
            row = await session.get(McpAccessKey, str(key_id or ""))
            if row is None or row.user_id != owner_id:
                return False
            await session.delete(row)
            await session.commit()
        logger.info("MCP access key removed", key_id=key_id)
        return True

    async def verify(self, presented: Any) -> Optional[AccessKey]:
        """The key a request presented, or None. Its last use is written at
        most every ``keys.last_used_resolution_s``."""
        if not isinstance(presented, str) or not presented.startswith(KEY_PREFIX):
            return None
        await self.ensure_schema()
        async with self.database.get_session() as session:
            result = await session.execute(select(McpAccessKey).where(McpAccessKey.key_hash == _hash(presented)))
            row = result.scalars().first()
            if row is None:
                return None
            found = AccessKey(id=row.id, owner_id=row.user_id, name=row.name)
            now = _utcnow()
            used = _aware(row.last_used_at)
            if used is None or now - used >= timedelta(seconds=keys_setting("last_used_resolution_s")):
                row.last_used_at = now
                session.add(row)
                await session.commit()
        return found


__all__ = ["AccessKey", "AccessKeyError", "AccessKeyStore", "KEY_PREFIX", "McpAccessKey"]
