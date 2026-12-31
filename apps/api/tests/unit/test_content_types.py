import pytest

from app.modules.files.content_types import recognize

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 20
MP4 = b"\0\0\0\x20ftypisom" + b"\0" * 20
EXE = b"MZ\x90\0" + b"\0" * 20
DOWNLOAD = "application/octet-stream"


@pytest.mark.parametrize(
    ("start", "declared", "expected"),
    [
        (PNG, "image/png", "image/png"),
        # A wrong name for another image is common, and harmless.
        (PNG, "image/jpeg", "image/png"),
        (PNG, "", "image/png"),
        (b"RIFF\0\0\0\0WEBPVP8 ", "image/webp", "image/webp"),
        (b"\0\0\0\x20ftypavif", "image/avif", "image/avif"),
        (MP4, "video/mp4", "video/mp4"),
        (MP4, "audio/mp4", "audio/mp4"),
        (b"\x1a\x45\xdf\xa3\0\0\0B\x82\x84webm", "video/webm; codecs=vp9", "video/webm"),
        (b"<?xml version='1.0'?><svg xmlns=''>", "image/svg+xml", "image/svg+xml"),
        (b"%PDF-1.7", "application/pdf", "application/pdf"),
        # Not shown in the browser, only downloaded.
        (EXE, "application/x-msdownload", DOWNLOAD),
        (b"<html><svg><script>", "text/html", DOWNLOAD),
        (b"\0\0\0\x20ftypheic", "image/heic", DOWNLOAD),
        (b"PK\x03\x04", "application/zip", DOWNLOAD),
        (b"hello", "", DOWNLOAD),
    ],
)
def test_recognizes_by_content(start: bytes, declared: str, expected: str) -> None:
    assert recognize(start, declared) == expected


@pytest.mark.parametrize("start", [EXE, b"<html><script>", MP4, b"%PDF-1.7", b""])
def test_refuses_a_disguise(start: bytes) -> None:
    assert recognize(start, "image/png") is None


def test_refuses_html_that_claims_to_be_a_drawing() -> None:
    assert recognize(b"<html><script>", "image/svg+xml") is None
