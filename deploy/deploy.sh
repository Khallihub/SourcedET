#!/bin/sh
# Run on the server, in the project folder: fetch the newest code from GitHub and restart what changed.
# Undo the code:      git checkout <commit> && docker compose <the same options> up -d --build
# Restore the data:   docker compose exec -T db pg_restore -U zena -d zena --clean --if-exists < backups/<file>
set -eu
cd "$(dirname "$0")/.."
run() { docker compose -f docker-compose.yml -f docker-compose.prod.yml --profile app "$@"; }

if [ -n "$(run ps -q --status running db)" ]; then
	(umask 077; mkdir -p backups
	 run exec -T db pg_dump -U zena -Fc zena </dev/null >backups/new.part)
	mv backups/new.part "backups/$(date +%Y%m%d-%H%M%S).dump"
	ls -1 backups/*.dump | sort -r | tail -n +4 | xargs -r rm --  # keep the last three
fi
git pull --ff-only
run up -d --build --remove-orphans
run exec -T caddy caddy reload --config /etc/caddy/Caddyfile </dev/null 2>/dev/null
docker image prune -f >/dev/null

. ./.env
for _ in $(seq 1 30); do
	if curl -fsS -m 5 "https://$DOMAIN/readyz" 2>/dev/null; then echo; run ps --format '{{.Service}} {{.Status}}'; exit; fi
	sleep 2
done
echo "The new version does not answer. See: docker compose logs api" >&2
exit 1
