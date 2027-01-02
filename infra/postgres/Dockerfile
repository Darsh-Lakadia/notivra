# PostgreSQL with WAL-G, which archives the write-ahead log and takes base backups to S3-compatible
# storage, for point-in-time recovery (docs/DEPLOYMENT_GUIDE.md, "Backups").
FROM postgres:18.7-trixie@sha256:6ffe8a1f493d046f17c6ba72238347d9b9c63bf90d1dd385ecee394942eaf8bc

ARG WALG_VERSION=v3.0.10
ARG TARGETARCH
# From the release's .sha256 files.
ARG WALG_SHA256_AMD64=481204eec9ca4418be345eea39da8dc6ff9cbcb16c7c259294b50477dc62f377
ARG WALG_SHA256_ARM64=165c22724471127d2a08cbd3ff33503454f5252f5c5a8ab4aa0116895b880a40

RUN apt-get update \
    && apt-get install --yes --no-install-recommends ca-certificates curl \
    && case "$TARGETARCH" in \
        arm64) arch=aarch64; sum="$WALG_SHA256_ARM64" ;; \
        *) arch=amd64; sum="$WALG_SHA256_AMD64" ;; \
    esac \
    && curl --fail --silent --show-error --location --output /usr/local/bin/wal-g \
        "https://github.com/wal-g/wal-g/releases/download/${WALG_VERSION}/wal-g-pg-24.04-${arch}" \
    && echo "${sum}  /usr/local/bin/wal-g" | sha256sum --check --strict \
    && chmod 755 /usr/local/bin/wal-g \
    && apt-get purge --yes curl && apt-get autoremove --yes \
    && rm -rf /var/lib/apt/lists/*

COPY init/ /docker-entrypoint-initdb.d/
COPY --chmod=755 archive.sh /usr/local/bin/archive-wal
