#!/bin/sh
# Run on the server, in the project folder: fetch the newest code from GitHub and restart what changed.
set -e
cd "$(dirname "$0")/.."
git pull --ff-only
docker compose -f docker-compose.yml -f docker-compose.prod.yml --profile app up -d --build --remove-orphans
docker image prune -f >/dev/null
docker compose -f docker-compose.yml -f docker-compose.prod.yml --profile app ps --format '{{.Service}} {{.Status}}'
