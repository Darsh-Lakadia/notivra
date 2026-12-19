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

## Consequences
- The API never streams file bytes.
- Any S3-compatible provider works: R2, B2, Tigris, or SeaweedFS for local development.
- Presigned URLs expire, so the frontend requests fresh ones through the redirect endpoint.
