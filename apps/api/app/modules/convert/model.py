"""What an export is made of, and what an import produces."""

import uuid
from dataclasses import dataclass, field

from app.modules.convert.nodes import Node


@dataclass(frozen=True)
class ExportPage:
    id: uuid.UUID
    title: str
    icon: str | None
    content: Node
    # 0 for the page that is exported, 1 for the pages inside it, and so on.
    depth: int
    # Where it goes in a bundle, without the extension, such as "Plans/Summer".
    path: str


@dataclass(frozen=True)
class Asset:
    """A file that the pages show, with its bytes."""

    id: uuid.UUID
    name: str
    content_type: str
    data: bytes
    # Where it goes in a bundle.
    path: str


@dataclass
class ExportContext:
    pages: list[ExportPage]
    assets: dict[uuid.UUID, Asset] = field(default_factory=dict)
    # Titles of the pages that links and mentions point to, as far as the user may see them.
    titles: dict[uuid.UUID, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self._paths = {page.id: page.path for page in self.pages}

    def title_of(self, page_id: uuid.UUID | None) -> str:
        if page_id is None or page_id not in self.titles:
            return "A page"
        return self.titles[page_id] or "Untitled"

    def path_of(self, page_id: uuid.UUID | None) -> str | None:
        """The page's place in the bundle, if it is part of it."""
        return None if page_id is None else self._paths.get(page_id)

    def asset(self, file_id: object) -> Asset | None:
        try:
            return self.assets.get(uuid.UUID(str(file_id)))
        except ValueError:
            return None


@dataclass(frozen=True)
class ImportedImage:
    """A picture that was inside the imported file. Its node has `fileId` = `placeholder`."""

    placeholder: str
    data: bytes
    content_type: str


@dataclass
class ImportedDocument:
    title: str
    content: Node
    icon: str | None = None
    images: list[ImportedImage] = field(default_factory=list)
    # What could not be brought over, for the user.
    warnings: list[str] = field(default_factory=list)
