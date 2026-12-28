#!/usr/bin/env bash
# Consistent backup of PostgreSQL and the filedata volume (spec 005, research R9).
#
#   ./scripts/backup.sh             upload to gs://$BACKUP_BUCKET/backups/<UTC timestamp>/
#   ./scripts/backup.sh --to DIR    write the files to DIR instead (tests, manual copies)
#
# Run in /opt/febio on the VM (or in the repository root with COMPOSE_FILE set). Uploads and
# imports change the database and the files in separate steps, so api, worker, solver-worker and scheduler
# are stopped while the dump and the archive are taken; database and broker keep running.
# They are started again in every case (REQ-DP-041).
set -euo pipefail

log() { printf '[backup] %s\n' "$*"; }

export COMPOSE_FILE="${COMPOSE_FILE:-compose.yaml:compose.prod.yaml}"
# The image tag deploy.sh last started; without it compose.prod.yaml would fall back to
# ":staging", which is not on the VM (review of PR #32).
if [[ -z "${IMAGE_TAG:-}" && -f DEPLOYED_TAG ]]; then
  export "$(cat DEPLOYED_TAG)"
fi

# Deployment, backup and restore never run at the same time on the VM (REQ-DP-034).
exec 9>.deploy.lock
flock 9
target=""
if [[ "${1:-}" == "--to" ]]; then
  target="${2:?usage: backup.sh [--to DIR]}"
elif [[ $# -gt 0 ]]; then
  echo "usage: backup.sh [--to DIR]" >&2
  exit 2
fi

bucket="${BACKUP_BUCKET:-}"
if [[ -z "$target" && -z "$bucket" && -f .env ]]; then
  bucket="$(sed -n 's/^BACKUP_BUCKET=//p' .env | tail -n 1)"
fi
if [[ -z "$target" && -z "$bucket" ]]; then
  echo "[backup] BACKUP_BUCKET is not set (environment or .env)" >&2
  exit 2
fi

work="$(mktemp -d)"
stopped=false

finish() {
  status=$?
  if [[ "$stopped" == true ]]; then
    log "starting api, worker, solver-worker and scheduler"
    docker compose up --detach --wait --no-deps api worker solver-worker scheduler || status=1
  fi
  rm -rf "$work"
  exit "$status"
}
trap finish EXIT

log "stopping api, worker, solver-worker and scheduler"
stopped=true
docker compose stop api worker solver-worker scheduler

log "dumping the database"
# shellcheck disable=SC2016 # expanded inside the db container
docker compose exec -T db sh -c 'pg_dump --format=custom -U "$POSTGRES_USER" "$POSTGRES_DB"' \
  > "$work/db.dump"

log "archiving uploaded files"
docker compose run --rm --no-deps -T --entrypoint tar api czf - -C /data . \
  > "$work/filedata.tar.gz"

if [[ -f DEPLOYED_COMMIT ]]; then
  cp DEPLOYED_COMMIT "$work/DEPLOYED_COMMIT"
else
  echo unknown > "$work/DEPLOYED_COMMIT"
fi

log "starting api, worker, solver-worker and scheduler"
docker compose up --detach --wait --no-deps api worker solver-worker scheduler
stopped=false

if [[ -n "$target" ]]; then
  mkdir -p "$target"
  cp "$work"/db.dump "$work"/filedata.tar.gz "$work"/DEPLOYED_COMMIT "$target"/
  log "written to $target"
else
  destination="gs://$bucket/backups/$(date -u +%Y-%m-%dT%H-%M-%SZ)/"
  gcloud storage cp "$work"/db.dump "$work"/filedata.tar.gz "$work"/DEPLOYED_COMMIT \
    "$destination"
  log "uploaded to $destination"
fi
log "sizes: $(du -h "$work"/db.dump "$work"/filedata.tar.gz | awk '{print $2 "=" $1}' | xargs)"
