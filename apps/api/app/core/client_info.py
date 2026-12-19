from dataclasses import dataclass
from ipaddress import ip_address
from typing import Annotated

from fastapi import Depends, Request

MAX_USER_AGENT = 512


@dataclass(frozen=True, slots=True)
class ClientInfo:
    """Where a request came from."""

    ip: str | None
    user_agent: str | None


def get_client_info(request: Request) -> ClientInfo:
    """Behind a proxy, uvicorn puts the real address here if FORWARDED_ALLOW_IPS trusts it."""
    try:
        ip = str(ip_address(request.client.host)) if request.client else None
    except ValueError:
        ip = None
    user_agent = request.headers.get("User-Agent")
    return ClientInfo(ip=ip, user_agent=user_agent[:MAX_USER_AGENT] if user_agent else None)


ClientInfoDep = Annotated[ClientInfo, Depends(get_client_info)]
