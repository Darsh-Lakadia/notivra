#!/bin/sh
# PostgreSQL's archive_command: send one WAL segment to the backup storage. Without a
# configured storage (WALG_S3_PREFIX unset) it succeeds without archiving, so that a server
# without backups configured does not fill its disk with unarchived WAL.
set -eu
if [ -z "${WALG_S3_PREFIX:-}" ]; then
  exit 0
fi
exec wal-g wal-push "$1"
