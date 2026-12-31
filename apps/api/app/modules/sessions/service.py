"""Sign-in sessions: an opaque token in a cookie, and its hash in the database (ADR-0009)."""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import cast

import structlog
from pydantic import BaseModel
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import ColumnElement
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.client_info import ClientInfo
from app.core.db import after_commit
from app.core.realtime import Realtime
from app.core.security import Actor, hash_token, new_token
from app.modules.sessions.models import UserSession
from app.modules.sessions.repository import SessionRepository

SLIDING_LIFETIME = timedelta(days=30)
ABSOLUTE_LIFETIME = timedelta(days=90)
TOUCH_INTERVAL = timedelta(minutes=5)
CACHE_SECONDS = 60
_REVOKED = "revoked"

logger = structlog.stdlib.get_logger(__name__)


class _CachedSession(BaseModel):
    user_id: uuid.UUID
    session_id: uuid.UUID
    expires_at: datetime


class SessionService:
    def __init__(self, session: AsyncSession, valkey: Redis) -> None:
        self._session = session
        self._sessions = SessionRepository(session)
        self._valkey = valkey
        self._realtime = Realtime(valkey)

    def start(self, user_id: uuid.UUID, client: ClientInfo) -> str:
        """Return the token for the session cookie."""
        token = new_token()
        now = datetime.now(UTC)
        self._sessions.add(
            UserSession(
                user_id=user_id,
                token_hash=hash_token(token),
                user_agent=client.user_agent,
                ip=client.ip,
                last_seen_at=now,
                expires_at=now + SLIDING_LIFETIME,
                absolute_expires_at=now + ABSOLUTE_LIFETIME,
            )
        )
        return token

    async def resolve(self, token: str) -> Actor | None:
        token_hash = hash_token(token)
        cached = await self._read_cache(token_hash)
        if cached == _REVOKED:
            return None
        now = datetime.now(UTC)
        if cached is not None:
            entry = _CachedSession.model_validate_json(cached)
            if entry.expires_at <= now:
                return None
            return Actor(user_id=entry.user_id, session_id=entry.session_id)

        user_session = await self._sessions.get_active(token_hash)
        if user_session is None:
            return None
        # Not on every request, to avoid a write each time.
        if now - user_session.last_seen_at >= TOUCH_INTERVAL:
            user_session.last_seen_at = now
            user_session.expires_at = min(now + SLIDING_LIFETIME, user_session.absolute_expires_at)
        await self._write_cache(token_hash, user_session)
        return Actor(user_id=user_session.user_id, session_id=user_session.id)

    async def list_active(self, user_id: uuid.UUID) -> Sequence[UserSession]:
        return await self._sessions.list_active(user_id)

    async def revoke(self, token: str) -> uuid.UUID | None:
        """End a session and return its user, or None when it had already ended."""
        revoked = await self._revoke(UserSession.token_hash == hash_token(token))
        return revoked[0].user_id if revoked else None

    async def revoke_one(self, user_id: uuid.UUID, session_id: uuid.UUID) -> bool:
        return bool(
            await self._revoke(UserSession.user_id == user_id, UserSession.id == session_id)
        )

    async def revoke_all(self, user_id: uuid.UUID, *, keep: uuid.UUID | None = None) -> None:
        """Sign a user out everywhere, except in the session to keep."""
        conditions = [UserSession.user_id == user_id]
        if keep is not None:
            conditions.append(UserSession.id != keep)
        await self._revoke(*conditions)

    async def _revoke(self, *conditions: ColumnElement[bool]) -> Sequence[UserSession]:
        revoked = await self._sessions.revoke(*conditions)
        hashes = [user_session.token_hash for user_session in revoked]

        async def forget() -> None:
            # A marker instead of a delete: a request that read the session just before this
            # commit could otherwise still put it back into the cache.
            for token_hash in hashes:
                await self._valkey.set(_cache_key(token_hash), _REVOKED, ex=CACHE_SECONDS * 2)

        after_commit(self._session, forget)
        for user_id in {user_session.user_id for user_session in revoked}:
            # Afterwards: the check must not find the session in the cache.
            self._realtime.access_changed(self._session, user_id=user_id)
        return revoked

    async def _read_cache(self, token_hash: bytes) -> str | None:
        try:
            # The client decodes responses, which its types do not know.
            return cast("str | None", await self._valkey.get(_cache_key(token_hash)))
        except RedisError as exc:
            logger.warning("session_cache_unavailable", error=repr(exc))
            return None

    async def _write_cache(self, token_hash: bytes, user_session: UserSession) -> None:
        entry = _CachedSession(
            user_id=user_session.user_id,
            session_id=user_session.id,
            expires_at=user_session.expires_at,
        )
        try:
            # nx: never overwrite the marker of a revoked session.
            await self._valkey.set(
                _cache_key(token_hash), entry.model_dump_json(), ex=CACHE_SECONDS, nx=True
            )
        except RedisError as exc:
            logger.warning("session_cache_unavailable", error=repr(exc))


def _cache_key(token_hash: bytes) -> str:
    return f"session:{token_hash.hex()}"
