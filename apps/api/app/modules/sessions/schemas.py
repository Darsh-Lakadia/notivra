import uuid
from datetime import datetime
from ipaddress import IPv4Address, IPv6Address

from pydantic import BaseModel


class SessionResponse(BaseModel):
    """A device where the user is signed in."""

    id: uuid.UUID
    user_agent: str | None
    ip: IPv4Address | IPv6Address | None
    created_at: datetime
    last_seen_at: datetime
    is_current: bool
