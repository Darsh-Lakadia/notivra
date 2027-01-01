"""PDFs from print HTML, with WeasyPrint.

WeasyPrint needs Pango, which the worker image has. It is imported when a PDF is made, so that
the rest of the app runs without it.
"""

import uuid
from typing import Any

from app.modules.convert.model import ExportContext

_ASSET = "asset:"


def render_pdf(html: str, context: ExportContext) -> bytes:
    from weasyprint import HTML
    from weasyprint.urls import URLFetcher, URLFetcherResponse

    class AssetFetcher(URLFetcher):  # type: ignore[misc]  # WeasyPrint has no types
        """Only the export's own files. Nothing is loaded from the network or the disk."""

        def fetch(self, url: str, headers: Any = None) -> Any:  # noqa: ARG002 - its signature
            if not url.startswith(_ASSET):
                raise ValueError("Only the export's own files are shown.")
            asset = context.asset(uuid.UUID(url.removeprefix(_ASSET)))
            if asset is None:
                raise ValueError("Not part of the export.")
            return URLFetcherResponse(
                url, body=asset.data, headers={"Content-Type": asset.content_type}
            )

    document = HTML(string=html, url_fetcher=AssetFetcher(), base_url="asset:/")
    data: bytes = document.write_pdf()
    return data
