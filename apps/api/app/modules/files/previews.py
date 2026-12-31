"""Smaller pictures of files: of images, and of the first page of PDFs. They run in a worker."""

import io
import warnings

import pypdfium2
from PIL import Image

PREVIEW_TYPE = "image/webp"
# Wide enough for a page at full width on a sharp screen.
PREVIEW_WIDTH = 1600
# Larger files are not read into memory for a preview.
MAX_SOURCE_BYTES = 64 * 1024 * 1024
# Images claim their size before they are decoded. Anything larger is not decoded at all.
MAX_PIXELS = 80_000_000

_IMAGES = {"image/png", "image/jpeg", "image/gif", "image/webp", "image/avif"}
# Pillow reads only these, whatever the bytes look like. Fewer decoders, fewer ways in.
_FORMATS = ("PNG", "JPEG", "GIF", "WEBP", "AVIF")


def can_preview(content_type: str | None, size: int) -> bool:
    return size <= MAX_SOURCE_BYTES and (
        content_type in _IMAGES or content_type == "application/pdf"
    )


class PreviewFailed(Exception):
    """The file could not be read as what it claims to be."""


def make_preview(data: bytes, content_type: str) -> bytes:
    """A WebP picture at most PREVIEW_WIDTH wide."""
    image = _first_page(data) if content_type == "application/pdf" else _image(data)
    image.thumbnail((PREVIEW_WIDTH, PREVIEW_WIDTH * 4))
    if image.mode not in {"RGB", "RGBA"}:
        image = image.convert(
            "RGBA" if "A" in image.getbands() or "transparency" in image.info else "RGB"
        )
    output = io.BytesIO()
    image.save(output, "WEBP", quality=80, method=4)
    return output.getvalue()


def _image(data: bytes) -> Image.Image:
    with warnings.catch_warnings():
        # A decompression bomb is an error here, not a warning.
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        try:
            image = Image.open(io.BytesIO(data), formats=_FORMATS)
            if image.width * image.height > MAX_PIXELS:
                raise PreviewFailed("The image is too large.")
            image.load()
        except (
            OSError,
            ValueError,
            Image.DecompressionBombWarning,
            Image.DecompressionBombError,
        ) as exc:
            raise PreviewFailed(str(exc)) from exc
    return image


def _first_page(data: bytes) -> Image.Image:
    try:
        document = pypdfium2.PdfDocument(data)
    except pypdfium2.PdfiumError as exc:
        raise PreviewFailed(str(exc)) from exc
    try:
        if len(document) == 0:
            raise PreviewFailed("The PDF has no pages.")
        page = document[0]
        width, _ = page.get_size()
        # Points are 1/72 inch. The scale makes the picture PREVIEW_WIDTH wide, at most.
        scale = min(PREVIEW_WIDTH / max(width, 1), 4)
        picture: Image.Image = page.render(scale=scale).to_pil()
        return picture.convert("RGB")
    except pypdfium2.PdfiumError as exc:
        raise PreviewFailed(str(exc)) from exc
    finally:
        document.close()
