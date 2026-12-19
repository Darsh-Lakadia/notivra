"""Valkey client. Valkey speaks the Redis protocol, so the standard `redis` client is used."""

from fastapi import Request
from redis.asyncio import Redis

from app.core.config import Settings


def create_valkey(settings: Settings) -> Redis:
    return Redis.from_url(
        str(settings.valkey_url),
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=5,
    )


def get_valkey(request: Request) -> Redis:
    valkey: Redis = request.app.state.valkey
    return valkey
