#!/bin/sh
# Runs on the server every night (app-backup.timer, set up by bootstrap.sh):
#   1. a WAL-G base backup to the primary backup storage; with the archived WAL this gives
#      point-in-time recovery for the last 7 days;
#   2. a pg_dump, encrypted on the server, to a second provider (its lifecycle rule keeps 30 days);
#   3. on Sundays, a copy of all uploaded files to the second provider.
# Settings in /srv/app/backup.env (template: infra/compose/backup.env.example).
set -eu
cd /srv/app
set -a; . ./backup.env; set +a
compose() { docker compose --file compose.prod.yaml "$@"; }
rclone() {
  docker run --rm --env-file backup.env --volume /srv/app/dumps:/dumps \
    rclone/rclone:1.76.1@sha256:62dae32d3bf7a5d665b6bdb184ae8a154f94a4ef3481de0172d9f25768166134 "$@"
}

compose exec -T --user postgres postgres sh -c 'wal-g backup-push "$PGDATA" && wal-g delete retain FULL 7 --confirm'

mkdir -p dumps
name="app-$(date --utc +%Y%m%dT%H%MZ).dump.enc"
compose exec -T --user postgres postgres sh -c 'pg_dump --format=custom --username="$POSTGRES_USER" "$POSTGRES_DB"' \
  | openssl enc -aes-256-cbc -pbkdf2 -iter 600000 -salt -pass env:DUMP_PASSPHRASE -out "dumps/$name"
# The bucket's lifecycle rule removes dumps after 30 days; this key cannot delete.
rclone copy "/dumps/$name" "secondary:$SECONDARY_BUCKET/dumps/"
rm -f "dumps/$name"

if [ "$(date +%u)" = 7 ]; then
  # Copy, not sync: files deleted in the app stay in the copy until the lifecycle rule ends them.
  rclone copy "primary:$FILES_BUCKET" "secondary:$SECONDARY_BUCKET/files/"
fi

# Tells the monitor that the backup ran; it alerts when the ping does not come.
if [ -n "${BACKUP_PING_URL:-}" ]; then
  curl --fail --silent --max-time 10 --retry 3 "$BACKUP_PING_URL" > /dev/null
fi
echo "Backup done: $name"
