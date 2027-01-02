# PostgreSQL with WAL-G, which archives the write-ahead log and takes base backups to S3-compatible
# storage, for point-in-time recovery (docs/DEPLOYMENT_GUIDE.md, "Backups").

# WAL-G from its tagged commit, with a current Go and golang.org/x/net: the release binary was
# built with an older Go whose standard library has known vulnerabilities.
FROM golang:1.27.5-trixie@sha256:9e90ede802d84ae4c908cea5ebd9751386bd5c925d94e51c45b38844341e4e50 AS walg
ARG WALG_VERSION=v3.0.10
ARG WALG_COMMIT=c4f30d45e0ff829df1ca68033992e48c16051fcc
RUN apt-get update \
    && apt-get install --yes --no-install-recommends libsodium-dev \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /src
RUN git clone --quiet --depth 1 --branch "$WALG_VERSION" https://github.com/wal-g/wal-g.git . \
    && test "$(git rev-parse HEAD)" = "$WALG_COMMIT"
RUN --mount=type=cache,target=/root/go/pkg/mod \
    go get golang.org/x/net@v0.65.0 \
    && cd main/pg \
    && go build -mod=mod -trimpath -tags "disable_grpc_modules grpcnotrace libsodium" -o /wal-g \
        -ldflags "-s -w -X github.com/wal-g/wal-g/cmd/pg.walgVersion=${WALG_VERSION} -X github.com/wal-g/wal-g/cmd/pg.gitRevision=${WALG_COMMIT}"

FROM postgres:18.7-trixie@sha256:6ffe8a1f493d046f17c6ba72238347d9b9c63bf90d1dd385ecee394942eaf8bc
RUN apt-get update \
    && apt-get install --yes --no-install-recommends libsodium23 \
    && rm -rf /var/lib/apt/lists/* \
    # The server runs as postgres from the start, so the entrypoint never needs gosu to switch.
    && rm /usr/local/bin/gosu
COPY --from=walg /wal-g /usr/local/bin/wal-g
COPY init/ /docker-entrypoint-initdb.d/
COPY --chmod=755 archive.sh /usr/local/bin/archive-wal
USER postgres
