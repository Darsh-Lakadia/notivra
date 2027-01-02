#!/bin/sh
# Runs on the server: deploy.sh <commit>. Pulls that commit's images, runs the migrations, starts
# the new containers and waits until they are healthy. When they are not, the previous images
# are started again. Migrations are not undone, which is why every migration must keep working
# with the code before it (docs/DEPLOYMENT_GUIDE.md, "Migrations").
set -eu
cd /srv/app
tag="$1"
case "$tag" in
  *[!0-9a-f]* | "") echo "usage: deploy.sh <full commit SHA>" >&2; exit 2 ;;
esac

previous=$(sed -n 's/^IMAGE_TAG=//p' .env)
set_tag() { sed -i "s/^IMAGE_TAG=.*/IMAGE_TAG=$1/" .env; }
compose() { docker compose --file compose.prod.yaml "$@"; }

mkdir -p maintenance
set_tag "$tag"
compose pull --quiet
if compose up --detach --wait --wait-timeout 300 --remove-orphans; then
  echo "$(date --utc +%FT%TZ) $tag" >> deploys.log
  # Keep the images of the last few releases for rollbacks.
  docker image prune --all --force --filter "until=336h" > /dev/null
  echo "Deployed $tag"
  exit 0
fi

echo "The new containers did not become healthy; starting $previous again." >&2
compose logs --no-color --tail 100 >&2 || true
if [ -n "$previous" ]; then
  set_tag "$previous"
  compose up --detach --wait --wait-timeout 300 --remove-orphans
fi
exit 1
