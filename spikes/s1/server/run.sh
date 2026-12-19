#!/bin/sh
# Start a gateway limited to one CPU: ./run.sh NAME PORT. Needs the development stack's
# postgres and valkey, and once: docker exec app-dev-postgres-1 createdb -U app spike
docker rm -f "$1" >/dev/null 2>&1
docker run -d --name "$1" --cpus=1 --network app-dev_default -p "127.0.0.1:$2:8000" \
  -e DATABASE_URL=postgresql://app:app@postgres:5432/spike \
  -e VALKEY_URL=redis://valkey:6379/1 s1
