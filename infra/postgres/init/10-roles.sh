#!/bin/sh
# Runs once, when the database is created. The owner runs migrations; the app runs as a role with
# fewer rights (apps/api/app/core/runtime_role.py grants them after each migration).
set -eu
psql --variable=ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<SQL
CREATE ROLE app_runtime LOGIN PASSWORD '${APP_RUNTIME_PASSWORD:?set APP_RUNTIME_PASSWORD}';
GRANT CONNECT ON DATABASE "$POSTGRES_DB" TO app_runtime;
SQL
