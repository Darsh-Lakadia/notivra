import uuid
from datetime import datetime
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.core.authz import AccessLevel
from app.core.pagination import PageParams
from app.modules.documents.models import MAX_REVISION_NAME
from app.modules.pages.models import MAX_TITLE
from app.modules.users.schemas import UserSummary
from app.modules.workspaces.schemas import Emoji

Title = Annotated[str, StringConstraints(max_length=MAX_TITLE)]
CoverPreset = Literal[
    "stone", "sky", "sage", "sand", "rose", "dusk", "meadow", "ocean", "ember", "night"
]


class CreatePageRequest(BaseModel):
    """The client chooses the ID, so it can show the page at once and repeat a failed request."""

    id: uuid.UUID
    workspace_id: uuid.UUID
    # Left out for a page at the top of the workspace.
    parent_id: uuid.UUID | None = None
    title: Title = ""
    icon: Emoji | None = None
    # A database gets a title property, tags and a table view.
    kind: Literal["page", "database"] = "page"


PageKind = Literal["page", "database", "row"]


class PageCover(BaseModel):
    """One of the app's own covers or an uploaded image."""

    preset: CoverPreset | None = None
    file_id: uuid.UUID | None = None
    # Which part of a tall image shows, in percent from its top.
    position: int = Field(default=50, ge=0, le=100)

    @model_validator(mode="after")
    def _require_one(self) -> Self:
        if (self.preset is None) == (self.file_id is None):
            raise ValueError("Choose either a preset or a file.")
        return self


class UpdatePageRequest(BaseModel):
    """Fields that are left out do not change. Icon and cover can be removed with `null`."""

    title: Title | None = None
    # An emoji replaces an image, and the other way round.
    icon: Emoji | None = None
    icon_file_id: uuid.UUID | None = None
    cover: PageCover | None = None
    full_width: bool | None = None
    is_locked: bool | None = None

    @model_validator(mode="after")
    def _require_one_icon(self) -> Self:
        if self.icon is not None and self.icon_file_id is not None:
            raise ValueError("Choose either an emoji or an image.")
        return self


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
    icon_file_id: uuid.UUID | None
    kind: PageKind


class PageNode(PageSummary):
    """A page in the sidebar."""

    parent_id: uuid.UUID | None
    # Whether there is a page below it that the user can see.
    has_children: bool
    # What the user may do with this page.
    access: AccessLevel


class FoundPage(PageSummary):
    """A search result."""

    # The pages above that the user can see, from the top.
    breadcrumbs: list[PageSummary]


class SearchResult(FoundPage):
    workspace_id: uuid.UUID
    updated_at: datetime
    # A few words around the matches in the content, which are between U+E000 and U+E001.
    # None when only the title matched.
    snippet: str | None


class PageResponse(PageSummary):
    workspace_id: uuid.UUID
    parent_id: uuid.UUID | None
    # What the user may do with this page.
    access: AccessLevel
    is_favorite: bool
    cover: PageCover | None
    full_width: bool
    is_locked: bool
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


class PageContent(BaseModel):
    # ProseMirror JSON. None until somebody opened the page for the first time.
    content: dict[str, Any] | None


RevisionName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_REVISION_NAME)
]


class SaveRevisionRequest(BaseModel):
    name: RevisionName


class RevisionSummary(BaseModel):
    """A version of a page. Without a name it was kept automatically."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    name: str | None
    # Who saved it, or who had edited the page last.
    author: UserSummary | None
    created_at: datetime


class RevisionResponse(RevisionSummary):
    page_id: uuid.UUID
    # ProseMirror JSON, as the editor shows it.
    content: dict[str, Any]


# --- Sharing ---

SharedLevel = Literal["can_view", "can_comment", "can_edit", "full_access"]


class PermissionEntry(BaseModel):
    """Access shared with one person, or with every member when `user` is null."""

    id: uuid.UUID
    user: UserSummary | None
    access_level: SharedLevel
    # Set when it was shared on a page above, which this page inherits from.
    inherited_from: PageSummary | None


class ShareLinkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    include_subpages: bool
    expires_at: datetime | None
    created_at: datetime


class NewShareLink(ShareLinkResponse):
    # Shown once. Only its hash is stored, so a lost link cannot be shown again.
    token: str


class SharingResponse(BaseModel):
    inherit_permissions: bool
    # Every member's access, unless the page or one above it stops inheriting.
    member_default_access: AccessLevel
    # The nearest page above that stops inheriting, if any.
    restricted_by: PageSummary | None
    entries: list[PermissionEntry]
    # Only for those who can manage the page.
    links: list[ShareLinkResponse] | None


class SetPermissionRequest(BaseModel):
    # Null shares with every member of the workspace. Guests are never included.
    user_id: uuid.UUID | None
    access_level: SharedLevel


class InheritanceRequest(BaseModel):
    inherit_permissions: bool


class CreateShareLinkRequest(BaseModel):
    include_subpages: bool = True
    expires_at: datetime | None = None


class SharedPageInfo(PageSummary):
    cover: PageCover | None
    full_width: bool


class SharedPage(BaseModel):
    """A page as anyone with the link sees it."""

    page: SharedPageInfo
    # ProseMirror JSON. Null until somebody wrote in the page.
    content: dict[str, Any] | None
    # The shared pages directly below.
    children: list[PageSummary]
    # From the shared page down to the parent of this one.
    breadcrumbs: list[PageSummary]
    # Pages the content links to that the link shows too. Other links show no title.
    linked_pages: list[PageSummary]


# --- Comments ---

ThreadStatus = Literal["open", "resolved"]


class CommentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    # None when the account is gone.
    author: UserSummary | None
    # ProseMirror JSON: paragraphs of text with marks, mentions of people and pages.
    body: dict[str, Any]
    created_at: datetime
    edited_at: datetime | None
    deleted_at: datetime | None


class ThreadResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    page_id: uuid.UUID
    is_inline: bool
    # The text an inline thread was started on.
    quote: str | None
    status: ThreadStatus
    created_by: uuid.UUID | None
    created_at: datetime
    resolved_by: uuid.UUID | None
    resolved_at: datetime | None
    comments: list[CommentResponse]


class StartThreadRequest(BaseModel):
    # Chosen by the browser, which puts it in the document's comment mark.
    id: uuid.UUID
    is_inline: bool = False
    quote: str | None = Field(default=None, max_length=2000)
    body: dict[str, Any]


class CommentRequest(BaseModel):
    body: dict[str, Any]


class ThreadParams(BaseModel):
    status: ThreadStatus | None = None


# --- Notifications ---

NotificationType = Literal[
    "mention", "comment_reply", "invite", "share", "export_ready", "import_done"
]


class NotificationResponse(BaseModel):
    id: uuid.UUID
    type: NotificationType
    created_at: datetime
    read_at: datetime | None
    # Who did it. None for the system, or when the account is gone.
    actor: UserSummary | None
    page: PageSummary | None
    thread_id: uuid.UUID | None
    comment_id: uuid.UUID | None
    # The start of the comment, for mentions in comments and replies.
    excerpt: str | None
    # For `share`: the access that was given.
    access_level: AccessLevel | None
    # For `export_ready` and `import_done`: the export or import.
    job_id: uuid.UUID | None


class NotificationParams(PageParams):
    unread: bool = False


class UnreadCount(BaseModel):
    count: int


# --- Exports and imports ---

ExportFormatName = Literal["pdf", "docx", "markdown", "html", "json"]
JobStatus = Literal["queued", "running", "done", "failed"]


class ExportRequest(BaseModel):
    format: ExportFormatName
    # With the pages inside it, and inside those. Markdown and HTML then come as a ZIP file.
    include_subpages: bool = False


class ImportRequest(BaseModel):
    """A file uploaded to the page. Its content replaces the page's content."""

    file_id: uuid.UUID


class JobResponse(BaseModel):
    id: uuid.UUID
    kind: Literal["export", "import"]
    # What was exported to, or imported from.
    format: ExportFormatName
    status: JobStatus
    page_id: uuid.UUID | None
    # For a finished export: the file to download.
    result_name: str | None
    result_size: int | None
    # Why it failed.
    error: str | None
    # What an import could not bring over.
    warnings: list[str]
    created_at: datetime
    finished_at: datetime | None
