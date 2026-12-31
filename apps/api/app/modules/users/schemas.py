import uuid
from functools import lru_cache
from typing import Annotated
from zoneinfo import available_timezones

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.modules.users.models import MAX_DISPLAY_NAME

Password = Annotated[str, Field(min_length=12, max_length=128)]
# No minimum: the rules for new passwords must not lock out older accounts.
ExistingPassword = Annotated[str, Field(min_length=1, max_length=128)]
DisplayName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_DISPLAY_NAME)
]

_timezones = lru_cache(available_timezones)


def _known_timezone(value: str) -> str:
    if value not in _timezones():
        raise ValueError("This time zone does not exist.")
    return value


Timezone = Annotated[str, AfterValidator(_known_timezone)]
# A BCP 47 language tag such as "en" or "pt-BR".
Locale = Annotated[str, Field(pattern=r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})*$", max_length=35)]


class CurrentUser(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str
    avatar_id: uuid.UUID | None
    locale: str | None
    timezone: str | None


class UserSummary(BaseModel):
    """What other members of a workspace see."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str
    avatar_id: uuid.UUID | None


class UpdateProfileRequest(BaseModel):
    """Fields that are left out do not change. `null` goes back to the browser's setting."""

    display_name: DisplayName | None = None
    locale: Locale | None = None
    timezone: Timezone | None = None
