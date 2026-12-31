# ADR-0011: Direct-to-storage uploads with presigned URLs

- **Status:** Accepted
- **Date:** 2026-12-16

## Context
Files must not be stored in PostgreSQL, uploads can be large, and API bandwidth and memory should not grow with file size.

## Decision
- The API authorizes the upload and returns a presigned `PUT`, or multipart presigned parts for large files.
- The client uploads straight to the S3-compatible bucket.
- A worker checks magic bytes and size, then generates previews.
- **Downloads:** an authorized `GET /files/{id}/content` returns a 302 to a short-lived presigned `GET`.
- **Unsafe types** are always served as attachments.
- **References** are tracked through `document_references`, and garbage collection respects trash and revisions.

## Built in Phase 6 (2026-12-31)
- Files up to 16 MiB use one signed `PUT` whose signature includes the size. Larger ones use parts of at least 16 MiB (more for files above 160 GB, since there are at most 10,000 parts). The API lists the received parts itself before joining them, so the browser cannot claim parts it did not send.
- The type check runs when the upload is completed, not in a worker. Previews and garbage collection come in Phase 8.
- Profile pictures are small and go through the API.

## Consequences
- The API never streams file bytes.
- Any S3-compatible provider works: R2, B2, Tigris, or SeaweedFS for local development.
- Presigned URLs expire, so the frontend requests fresh ones through the redirect endpoint.
