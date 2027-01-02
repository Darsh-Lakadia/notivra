"""Whether a password is known from data breaches, asked of the Pwned Passwords service.

Only the first 5 characters of the password's SHA-1 hash leave the server (k-anonymity), and the
answer is padded so that its size tells nothing either. When the service cannot be reached, the
password is accepted: a breach list is a help, not a gate that should lock people out.
"""

import hashlib

import aiohttp
import structlog

RANGE_URL = "https://api.pwnedpasswords.com/range/"
TIMEOUT = aiohttp.ClientTimeout(total=3)

logger = structlog.stdlib.get_logger(__name__)


def _parse(body: str, suffix: str) -> bool:
    for line in body.splitlines():
        candidate, _, count = line.strip().partition(":")
        # Padding lines have a count of 0.
        if candidate == suffix and count.strip() not in ("", "0"):
            return True
    return False


async def is_leaked(password: str) -> bool:
    digest = hashlib.sha1(password.encode(), usedforsecurity=False).hexdigest().upper()
    prefix, suffix = digest[:5], digest[5:]
    try:
        async with (
            aiohttp.ClientSession(timeout=TIMEOUT) as client,
            client.get(RANGE_URL + prefix, headers={"Add-Padding": "true"}) as response,
        ):
            response.raise_for_status()
            return _parse(await response.text(), suffix)
    except (aiohttp.ClientError, TimeoutError) as exc:
        logger.warning("leaked_password_check_failed", error=repr(exc))
        return False
