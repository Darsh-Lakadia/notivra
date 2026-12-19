"""Password hashing, random tokens and the identity of whoever makes a request."""

import asyncio
import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

# OWASP's Argon2id recommendation with the least memory, because hashes run in parallel.
_hasher = PasswordHasher(time_cost=2, memory_cost=19 * 1024, parallelism=1)
# Compared against when an account does not exist, so that both cases take equally long.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe())


@dataclass(frozen=True, slots=True)
class Actor:
    """The signed-in user behind a request."""

    user_id: uuid.UUID
    session_id: uuid.UUID


async def hash_password(password: str) -> str:
    return await asyncio.to_thread(_hasher.hash, password)


async def verify_password(password: str, password_hash: str | None) -> bool:
    """Takes the same time when there is no hash to compare with."""

    def verify() -> bool:
        try:
            return _hasher.verify(password_hash or _DUMMY_HASH, password)
        except VerificationError, InvalidHashError:
            return False

    return await asyncio.to_thread(verify) and password_hash is not None


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def new_token() -> str:
    """256 random bits, safe to put in a URL or cookie."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> bytes:
    """Tokens are stored hashed. They are random, so a fast hash without a salt is enough."""
    return hashlib.sha256(token.encode()).digest()


def csrf_token(session_token: str) -> str:
    """Derived from the session, so a planted CSRF cookie is useless to an attacker."""
    return hmac.new(session_token.encode(), b"csrf", hashlib.sha256).hexdigest()
