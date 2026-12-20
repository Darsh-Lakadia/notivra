"""Sliding-window rate limits in Valkey, shared by every API process."""

import hashlib
import math
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from redis.asyncio import Redis

from app.core.config import Settings
from app.core.errors import RateLimited
from app.core.ids import new_id
from app.core.valkey import get_valkey

# Keeps the time of each attempt in a sorted set. For "5 per minute", the fifth most recent
# attempt decides: while it is less than a minute old, the next one is refused.
_SCRIPT = """
local time = redis.call('TIME')
local now = time[1] * 1000 + math.floor(time[2] / 1000)
local wait, longest = 0, 0
for i = 2, #ARGV, 2 do
  local attempts, window = tonumber(ARGV[i]), tonumber(ARGV[i + 1])
  local deciding = redis.call('ZREVRANGE', KEYS[1], attempts - 1, attempts - 1, 'WITHSCORES')
  if deciding[2] then wait = math.max(wait, tonumber(deciding[2]) + window - now) end
  longest = math.max(longest, window)
end
if wait > 0 then return wait end
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - longest)
redis.call('ZADD', KEYS[1], now, ARGV[1])
redis.call('PEXPIRE', KEYS[1], longest)
return 0
"""


@dataclass(frozen=True, slots=True)
class Limit:
    """Allowed attempts as (count, seconds). Several windows make the waiting time grow."""

    name: str
    windows: tuple[tuple[int, int], ...]


class RateLimiter:
    def __init__(self, valkey: Redis, *, enabled: bool = True) -> None:
        self._valkey = valkey
        self._script = valkey.register_script(_SCRIPT)
        self._enabled = enabled

    async def hit(self, limit: Limit, *subject: str) -> None:
        """Count one attempt, or raise RateLimited. Refused attempts do not extend the wait."""
        if not self._enabled:
            return
        windows = [value for count, seconds in limit.windows for value in (count, seconds * 1000)]
        wait_ms = await self._script(
            keys=[self._key(limit, subject)], args=[str(new_id()), *windows]
        )
        if wait_ms:
            seconds = math.ceil(int(wait_ms) / 1000)
            raise RateLimited(
                "Too many attempts. Please wait and try again.",
                headers={"Retry-After": str(seconds)},
            )

    async def reset(self, limit: Limit, *subject: str) -> None:
        await self._valkey.delete(self._key(limit, subject))

    @staticmethod
    def _key(limit: Limit, subject: tuple[str, ...]) -> str:
        # Hashed, so that email addresses do not end up in Valkey.
        digest = hashlib.sha256("\0".join(subject).encode()).hexdigest()
        return f"rate:{limit.name}:{digest}"


def get_limiter(request: Request, valkey: Annotated[Redis, Depends(get_valkey)]) -> RateLimiter:
    settings: Settings = request.app.state.settings
    return RateLimiter(valkey, enabled=settings.rate_limits_enabled)


LimiterDep = Annotated[RateLimiter, Depends(get_limiter)]
