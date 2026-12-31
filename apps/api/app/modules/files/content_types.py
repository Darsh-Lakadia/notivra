"""What a file really is, judged by its first bytes.

Names and types from the browser prove nothing. Files whose content is not recognized here can be
uploaded too, but browsers only ever download them.
"""

# Enough for every check below.
START_LENGTH = 4096
DOWNLOAD_ONLY = "application/octet-stream"
SVG = "image/svg+xml"

_SIGNATURES = (
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
    (b"%PDF-", "application/pdf"),
    (b"ID3", "audio/mpeg"),
    (b"\xff\xfb", "audio/mpeg"),
    (b"\xff\xf3", "audio/mpeg"),
    (b"\xff\xf2", "audio/mpeg"),
    (b"fLaC", "audio/flac"),
    (b"OggS", "audio/ogg"),
)
_RIFF = {b"WEBP": "image/webp", b"WAVE": "audio/wav"}
# The brands of files with the ISO media structure. All others are MP4 videos.
_BRANDS = {
    b"avif": "image/avif",
    b"avis": "image/avif",
    b"heic": DOWNLOAD_ONLY,
    b"heix": DOWNLOAD_ONLY,
    b"hevc": DOWNLOAD_ONLY,
    b"mif1": DOWNLOAD_ONLY,
    b"msf1": DOWNLOAD_ONLY,
    b"M4A ": "audio/mp4",
    b"M4B ": "audio/mp4",
    b"qt  ": "video/quicktime",
}
# Types that are always recognized, so that a file that claims one of them must prove it.
_PROVABLE = {
    "image/png",
    "image/jpeg",
    "image/gif",
    "image/webp",
    "image/avif",
    SVG,
    "video/mp4",
    "video/webm",
    "video/quicktime",
    "application/pdf",
}


def recognize(start: bytes, declared: str) -> str | None:
    """The type to serve the file as, or None when it is not what it claims to be."""
    declared = declared.partition(";")[0].strip().lower()
    found = _detect(start)
    if found.startswith("video/") and declared.startswith("audio/"):
        # Both use the same containers.
        found = found.replace("video/", "audio/")
    if found == DOWNLOAD_ONLY and declared == SVG and b"<svg" in start.lower():
        found = SVG
    if declared in _PROVABLE and _family(found) != _family(declared):
        return None
    return found


def is_image(content_type: str | None) -> bool:
    return content_type is not None and content_type.startswith("image/")


def is_playable(content_type: str) -> bool:
    return content_type.startswith(("video/", "audio/"))


def is_safe_inline(content_type: str) -> bool:
    """An SVG can contain scripts. As an image inside a page it still works, without them."""
    return content_type not in (SVG, DOWNLOAD_ONLY)


def _detect(start: bytes) -> str:
    for signature, content_type in _SIGNATURES:
        if start.startswith(signature):
            return content_type
    if start.startswith(b"RIFF"):
        return _RIFF.get(start[8:12], DOWNLOAD_ONLY)
    if start[4:8] == b"ftyp":
        return _BRANDS.get(start[8:12], "video/mp4")
    if start.startswith(b"\x1a\x45\xdf\xa3") and b"webm" in start[:64]:
        return "video/webm"
    return DOWNLOAD_ONLY


def _family(content_type: str) -> str:
    """A JPEG that is called .png is common and harmless."""
    return content_type.partition("/")[0]
