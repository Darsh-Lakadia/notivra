"""Cross-site request forgery protection for the cookie-authenticated API."""

import hmac
from urllib.parse import urlsplit

from fastapi import Request

from app.core.config import Settings
from app.core.errors import PermissionDenied
from app.core.security import csrf_token

SESSION_COOKIE = "sid"
CSRF_COOKIE = "csrf"
CSRF_HEADER = "X-CSRF-Token"
_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


class CsrfFailed(PermissionDenied):
    default_code = "csrf_failed"


async def verify_csrf(request: Request) -> None:
    """Unsafe requests must come from our own web app and, once signed in, prove it."""
    if request.method in _SAFE_METHODS:
        return
    settings: Settings = request.app.state.settings
    if _origin(request) != settings.web_origin:
        raise CsrfFailed("The request did not come from this website.")
    session_token = request.cookies.get(SESSION_COOKIE)
    if session_token is not None and not hmac.compare_digest(
        request.headers.get(CSRF_HEADER, "").encode(), csrf_token(session_token).encode()
    ):
        raise CsrfFailed("The security token is missing or wrong. Reload the page and try again.")


def _origin(request: Request) -> str | None:
    if origin := request.headers.get("Origin"):
        return origin
    if referer := request.headers.get("Referer"):
        parts = urlsplit(referer)
        return f"{parts.scheme}://{parts.netloc}"
    return None
