import asyncio
from collections.abc import Iterator

import pytest

from app.workers.bridge import AsyncBridge


class TimeLimitExceeded(SystemExit):
    """asyncio lets only SystemExit and KeyboardInterrupt escape from a callback."""


@pytest.fixture
def bridge() -> Iterator[AsyncBridge]:
    bridge = AsyncBridge()
    yield bridge
    bridge.close()


async def _current_loop() -> asyncio.AbstractEventLoop:
    return asyncio.get_running_loop()


def test_tasks_share_one_event_loop(bridge: AsyncBridge) -> None:
    assert bridge.run(_current_loop()) is bridge.run(_current_loop())


def test_exceptions_reach_the_caller(bridge: AsyncBridge) -> None:
    async def fail() -> None:
        raise ValueError("boom")

    with pytest.raises(ValueError, match="boom"):
        bridge.run(fail())


def test_interrupted_task_is_cleaned_up_and_the_bridge_stays_usable(bridge: AsyncBridge) -> None:
    """Celery raises its soft time limit from a signal handler, in the middle of the loop."""
    rolled_back = False

    async def slow() -> None:
        nonlocal rolled_back
        asyncio.get_running_loop().call_soon(_raise_time_limit)
        try:
            await asyncio.sleep(60)
        finally:
            rolled_back = True

    with pytest.raises(TimeLimitExceeded):
        bridge.run(slow())

    assert rolled_back
    assert bridge.run(asyncio.sleep(0, "still works")) == "still works"


def _raise_time_limit() -> None:
    raise TimeLimitExceeded
