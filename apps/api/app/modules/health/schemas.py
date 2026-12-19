from typing import Literal

from pydantic import BaseModel

CheckStatus = Literal["ok", "failed"]


class Liveness(BaseModel):
    status: Literal["ok"]


class Readiness(BaseModel):
    status: CheckStatus
    checks: dict[str, CheckStatus]
