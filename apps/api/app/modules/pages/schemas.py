import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.core.authz import AccessLevel
from app.modules.pages.models import MAX_TITLE
from app.modules.users.schemas import UserSummary
from app.modules.workspaces.schemas import Emoji

Title = Annotated[str, StringConstraints(max_length=MAX_TITLE)]


class CreatePageRequest(BaseModel):
    """The client chooses the ID, so it can show the page at once and repeat a failed request."""

    id: uuid.UUID
    workspace_id: uuid.UUID
    # Left out for a page at the top of the workspace.
    parent_id: uuid.UUID | None = None
    title: Title = ""
    icon: Emoji | None = None


class UpdatePageRequest(BaseModel):
    """Fields that are left out do not change. The icon can be removed with `null`."""

    title: Title | None = None
    icon: Emoji | None = None


class MovePageRequest(BaseModel):
    # `null` is the top of the workspace.
    parent_id: uuid.UUID | None
    # The page that comes right before it, or `null` for the first place. The page goes to the end
    # when this is left out, or when that page is no longer there.
    after_id: uuid.UUID | None = None


class MoveFavoriteRequest(BaseModel):
    after_id: uuid.UUID | None


class DuplicatePageRequest(BaseModel):
    include_subpages: bool = True


class PageSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    icon: str | None


class PageNode(PageSummary):
    """A page in the sidebar."""

    parent_id: uuid.UUID | None
    # Whether there is a page below it that the user can see.
    has_children: bool
    # What the user may do with this page.
    access: AccessLevel


class MoveTarget(PageSummary):
    """A page that another page can move into."""

    # The pages above that the user can see, from the top.
    breadcrumbs: list[PageSummary]


class PageResponse(PageSummary):
    workspace_id: uuid.UUID
    parent_id: uuid.UUID | None
    # What the user may do with this page.
    access: AccessLevel
    is_favorite: bool
    # The pages above that the user can see, from the top.
    breadcrumbs: list[PageSummary]
    creator: UserSummary | None
    # Who changed the page last.
    editor: UserSummary | None
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None
    deleted_at: datetime | None


class RecentPage(PageSummary):
    visited_at: datetime


class HiddenPage(PageSummary):
    """A page in the trash or the archive."""

    hidden_at: datetime
    access: AccessLevel
