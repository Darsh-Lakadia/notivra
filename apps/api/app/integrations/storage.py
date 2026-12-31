"""Files in an S3-compatible bucket.

Browsers upload and download directly, with addresses that are signed here for a short time.
"""

import asyncio
from collections.abc import AsyncIterator, Iterable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from http import HTTPStatus
from typing import TYPE_CHECKING
from urllib.parse import quote

from aiobotocore.config import AioConfig
from aiobotocore.session import get_session
from botocore.exceptions import ClientError

from app.core.config import Settings, get_settings

if TYPE_CHECKING:
    from types_aiobotocore_s3 import S3Client

# How long a browser may take to start sending a file, or a part of one.
UPLOAD_SECONDS = 3600


@dataclass(frozen=True, slots=True)
class Part:
    number: int
    size: int
    etag: str


class Storage:
    """Create one per process with `connect_storage`."""

    def __init__(self, client: S3Client, signer: S3Client, bucket: str) -> None:
        self._client = client
        # Knows the address that browsers use, which is part of the signature.
        self._signer = signer
        self._bucket = bucket

    async def check(self) -> None:
        """Raises when the bucket cannot be reached."""
        await self._client.head_bucket(Bucket=self._bucket)

    # --- Uploads from the browser ---

    async def sign_upload(self, key: str, size: int) -> str:
        """The bucket refuses a body of any other size."""
        return await self._signer.generate_presigned_url(
            "put_object",
            Params={"Bucket": self._bucket, "Key": key, "ContentLength": size},
            ExpiresIn=UPLOAD_SECONDS,
        )

    async def start_parts(self, key: str) -> str:
        """Begin an upload in parts. Returns its ID."""
        started = await self._client.create_multipart_upload(Bucket=self._bucket, Key=key)
        return started["UploadId"]

    async def sign_part(self, key: str, upload_id: str, number: int) -> str:
        return await self._signer.generate_presigned_url(
            "upload_part",
            Params={
                "Bucket": self._bucket,
                "Key": key,
                "UploadId": upload_id,
                "PartNumber": number,
            },
            ExpiresIn=UPLOAD_SECONDS,
        )

    async def list_parts(self, key: str, upload_id: str) -> list[Part]:
        """The parts that arrived, in order."""
        pages = self._client.get_paginator("list_parts").paginate(
            Bucket=self._bucket, Key=key, UploadId=upload_id
        )
        try:
            return [
                Part(part["PartNumber"], part["Size"], part["ETag"])
                async for page in pages
                for part in page.get("Parts", ())
            ]
        except ClientError as exc:
            # Discarded or joined already.
            if _is_missing(exc):
                return []
            raise

    async def join_parts(self, key: str, upload_id: str, parts: Iterable[Part]) -> None:
        await self._client.complete_multipart_upload(
            Bucket=self._bucket,
            Key=key,
            UploadId=upload_id,
            MultipartUpload={
                "Parts": [{"PartNumber": part.number, "ETag": part.etag} for part in parts]
            },
        )

    async def discard_parts(self, key: str, upload_id: str) -> None:
        try:
            await self._client.abort_multipart_upload(
                Bucket=self._bucket, Key=key, UploadId=upload_id
            )
        except ClientError as exc:
            # Discarded or joined already.
            if not _is_missing(exc):
                raise

    # --- Stored files ---

    async def get_size(self, key: str) -> int | None:
        """None when there is no such file."""
        try:
            return (await self._client.head_object(Bucket=self._bucket, Key=key))["ContentLength"]
        except ClientError as exc:
            if _is_missing(exc):
                return None
            raise

    async def read_start(self, key: str, length: int) -> bytes:
        answer = await self._client.get_object(
            Bucket=self._bucket, Key=key, Range=f"bytes=0-{length - 1}"
        )
        async with answer["Body"] as body:
            return await body.read()

    async def read(self, key: str) -> bytes:
        answer = await self._client.get_object(Bucket=self._bucket, Key=key)
        async with answer["Body"] as body:
            return await body.read()

    async def write(self, key: str, data: bytes, content_type: str) -> None:
        await self._client.put_object(
            Bucket=self._bucket, Key=key, Body=data, ContentType=content_type
        )

    async def delete(self, key: str) -> None:
        await self._client.delete_object(Bucket=self._bucket, Key=key)

    async def sign_download(
        self, key: str, *, name: str, content_type: str, inline: bool, seconds: int
    ) -> str:
        """The type and the name are set here, not by whoever uploaded the file."""
        disposition = "inline" if inline else "attachment"
        return await self._signer.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self._bucket,
                "Key": key,
                "ResponseContentType": content_type,
                "ResponseContentDisposition": f"{disposition}; filename*=UTF-8''{quote(name, '')}",
            },
            ExpiresIn=seconds,
        )

    # --- Setup ---

    async def prepare(self, web_origin: str) -> None:
        """Create the bucket if needed, and allow the web app to use it. Safe to repeat."""
        try:
            await self._client.head_bucket(Bucket=self._bucket)
        except ClientError as exc:
            if not _is_missing(exc):
                raise
            await self._client.create_bucket(Bucket=self._bucket)
        await self._client.put_bucket_cors(
            Bucket=self._bucket,
            CORSConfiguration={
                "CORSRules": [
                    {
                        "AllowedOrigins": [web_origin],
                        "AllowedMethods": ["GET", "PUT"],
                        "AllowedHeaders": ["*"],
                        "MaxAgeSeconds": 3600,
                    }
                ]
            },
        )


@asynccontextmanager
async def connect_storage(settings: Settings) -> AsyncIterator[Storage]:
    """Nothing is sent before the first use, so this works while the storage is down."""
    session = get_session()

    def client(url: str) -> AbstractAsyncContextManager[S3Client]:
        return session.create_client(
            "s3",
            endpoint_url=url.rstrip("/"),
            region_name=settings.s3_region,
            aws_access_key_id=settings.s3_access_key_id,
            aws_secret_access_key=settings.s3_secret_access_key.get_secret_value(),
            config=AioConfig(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
                # Other providers than AWS do not know the newer checksum headers.
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
                connect_timeout=5,
                read_timeout=30,
            ),
        )

    internal = str(settings.s3_endpoint_url)
    public = str(settings.s3_public_url or settings.s3_endpoint_url)
    async with client(internal) as internal_client, client(public) as signer:
        yield Storage(internal_client, signer, settings.s3_bucket)


def _is_missing(error: ClientError) -> bool:
    return error.response["ResponseMetadata"]["HTTPStatusCode"] == HTTPStatus.NOT_FOUND


async def _prepare() -> None:
    settings = get_settings()
    async with connect_storage(settings) as storage:
        await storage.prepare(settings.web_origin)


if __name__ == "__main__":
    # `python -m app.integrations.storage` sets up the bucket, as `alembic upgrade head` does for
    # the database.
    asyncio.run(_prepare())
