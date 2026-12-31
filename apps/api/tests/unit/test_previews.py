import io

import pypdfium2
import pytest
from PIL import Image

from app.modules.files.previews import (
    MAX_SOURCE_BYTES,
    PREVIEW_WIDTH,
    PreviewFailed,
    can_preview,
    make_preview,
)


def png(width: int, height: int, mode: str = "RGB") -> bytes:
    output = io.BytesIO()
    # Half see-through, when the mode allows it.
    Image.new(mode, (width, height), (255, 0, 0, 128)).save(output, "PNG")
    return output.getvalue()


def pdf() -> bytes:
    document = pypdfium2.PdfDocument.new()
    document.new_page(595, 842)
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


def opened(data: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(data))
    assert image.format == "WEBP"
    return image


def test_a_large_image_gets_smaller() -> None:
    image = opened(make_preview(png(4000, 1000), "image/png"))

    assert image.size == (PREVIEW_WIDTH, 400)


def test_a_small_image_keeps_its_size_and_transparency() -> None:
    image = opened(make_preview(png(20, 10, "RGBA"), "image/png"))

    assert (image.size, image.mode) == ((20, 10), "RGBA")


def test_the_first_page_of_a_pdf() -> None:
    image = opened(make_preview(pdf(), "application/pdf"))

    assert image.width == PREVIEW_WIDTH
    assert image.height == round(842 * PREVIEW_WIDTH / 595)


def test_broken_files_fail_cleanly() -> None:
    with pytest.raises(PreviewFailed):
        make_preview(b"\x89PNG\r\n\x1a\nbroken", "image/png")
    with pytest.raises(PreviewFailed):
        make_preview(b"%PDF-1.7 broken", "application/pdf")


def test_only_images_and_pdfs_that_are_not_too_large() -> None:
    assert can_preview("image/jpeg", 10)
    assert can_preview("application/pdf", 10)
    assert not can_preview("image/svg+xml", 10)
    assert not can_preview("video/mp4", 10)
    assert not can_preview("image/png", MAX_SOURCE_BYTES + 1)
