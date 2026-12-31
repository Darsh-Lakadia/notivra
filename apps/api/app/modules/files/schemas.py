import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.modules.files.models import MAX_FILE_NAME

FileName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_FILE_NAME)
]


class CreateFileRequest(BaseModel):
    """The client chooses the ID, so it can show the file at once and repeat a failed request."""

    id: uuid.UUID
    page_id: uuid.UUID
    name: FileName
    size_bytes: int = Field(ge=1)


class UploadInParts(BaseModel):
    """Every part has this size, except the last one."""

    part_size: int
    # The numbers of the parts that arrived already. They start at 1.
    received: list[int]


class FileUpload(BaseModel):
    """Where to send the content: either to one address or in parts."""

    url: str | None
    parts: UploadInParts | None


class CompleteFileRequest(BaseModel):
    # What the browser thinks it is. The content has the last word.
    content_type: str = Field(default="", max_length=255)


class SignPartsRequest(BaseModel):
    numbers: list[Annotated[int, Field(ge=1, le=10_000)]] = Field(min_length=1, max_length=20)


class SignedPart(BaseModel):
    number: int
    url: str


class FileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    size_bytes: int
    # `null` while the file is still being uploaded.
    content_type: str | None
    # A smaller picture is at /files/{id}/preview.
    has_preview: bool


class StorageKind(BaseModel):
    kind: Literal["image", "video", "audio", "pdf", "other"]
    count: int
    size_bytes: int


class LargeFile(BaseModel):
    id: uuid.UUID
    name: str
    size_bytes: int
    content_type: str | None
    page_id: uuid.UUID | None
    created_at: datetime


class StorageUsage(BaseModel):
    count: int
    size_bytes: int
    by_kind: list[StorageKind]
    # The largest files, for deciding what to delete.
    largest: list[LargeFile]
