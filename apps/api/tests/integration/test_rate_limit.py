import asyncio
from collections.abc import AsyncIterator

import pytest
from redis.asyncio import Redis

from app.core.config import Settings
from app.core.errors import RateLimited
from app.core.ids import new_id
from app.core.rate_limit import Limit, RateLimiter
from app.core.valkey import create_valkey


@pytest.fixture
async def valkey(settings: Settings) -> AsyncIterator[Redis]:
    async with create_valkey(settings) as valkey:
        yield valkey


@pytest.fixture
def subject() -> str:
    return str(new_id())


async def _wait_seconds(limiter: RateLimiter, limit: Limit, subject: str) -> int:
    with pytest.raises(RateLimited) as caught:
        await limiter.hit(limit, subject)
    assert caught.value.headers is not None
    return int(caught.value.headers["Retry-After"])


async def test_attempts_are_allowed_again_as_the_window_moves(valkey: Redis, subject: str) -> None:
    limiter, limit = RateLimiter(valkey), Limit("test", ((2, 1),))
    await limiter.hit(limit, subject)
    await limiter.hit(limit, subject)
    # Refused attempts must not extend the wait.
    for _ in range(5):
        assert await _wait_seconds(limiter, limit, subject) == 1

    await asyncio.sleep(1.1)

    await limiter.hit(limit, subject)


async def test_the_longest_applicable_wait_wins(valkey: Redis, subject: str) -> None:
    limiter, limit = RateLimiter(valkey), Limit("test", ((1, 1), (2, 100)))
    await limiter.hit(limit, subject)
    assert await _wait_seconds(limiter, limit, subject) == 1
    await asyncio.sleep(1.1)
    await limiter.hit(limit, subject)

    assert 95 <= await _wait_seconds(limiter, limit, subject) <= 100


async def test_simultaneous_attempts_cannot_exceed_the_limit(valkey: Redis, subject: str) -> None:
    limiter, limit = RateLimiter(valkey), Limit("test", ((5, 60),))

    results = await asyncio.gather(
        *(limiter.hit(limit, subject) for _ in range(30)), return_exceptions=True
    )

    assert results.count(None) == 5


async def test_subjects_and_limits_are_counted_separately(valkey: Redis, subject: str) -> None:
    limiter, limit = RateLimiter(valkey), Limit("test", ((1, 60),))
    await limiter.hit(limit, subject, "a")

    await limiter.hit(limit, subject, "b")
    await limiter.hit(Limit("other", ((1, 60),)), subject, "a")
    await limiter.reset(limit, subject, "a")
    await limiter.hit(limit, subject, "a")


async def test_subjects_are_not_readable_in_valkey(valkey: Redis, subject: str) -> None:
    await RateLimiter(valkey).hit(Limit("test", ((1, 60),)), f"{subject}@example.com")

    assert not [key async for key in valkey.scan_iter(f"*{subject}*")]
