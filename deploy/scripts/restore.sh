#!/usr/bin/env bash
# Restore a backup made by backup.sh (spec 005, research R9, REQ-DP-044).
#
#   ./scripts/restore.sh <timestamp>     from gs://$BACKUP_BUCKET/backups/<timestamp>/
#   ./scripts/restore.sh --from DIR      from a local copy
#
# Run in /opt/febio (or the repository root with COMPOSE_FILE set) with the stack running,
# for example on a fresh VM right after the first deployment. Replaces the database and the
# uploaded files; api, worker, solver-worker and scheduler are stopped meanwhile and started again.
set -euo pipefail

log() { printf '[restore] %s\n' "$*"; }

export COMPOSE_FILE="${COMPOSE_FILE:-compose.yaml:compose.prod.yaml}"
# The image tag deploy.sh last started; without it compose.prod.yaml would fall back to
# ":staging", which is not on the VM (review of PR #32).
if [[ -z "${IMAGE_TAG:-}" && -f DEPLOYED_TAG ]]; then
  export "$(cat DEPLOYED_TAG)"
fi

# Deployment, backup and restore never run at the same time on the VM (REQ-DP-034).
exec 9>.deploy.lock
flock 9
usage="usage: restore.sh <timestamp> | --from DIR"
work="$(mktemp -d)"
stopped=false

# After a failed restore the database and files may be half replaced: leave api, worker and
# scheduler stopped, so the platform never serves an inconsistent state; an operator restores
# again or starts them by hand (REQ-DP-044, review of PR #32).
finish() {
  status=$?
  if [[ "$stopped" == true && "$status" -ne 0 ]]; then
    echo "[restore] FAILED: api, worker, solver-worker and scheduler stay stopped. Fix the cause and run" \
      "restore.sh again, or start them with: docker compose up -d --wait" >&2
  fi
  rm -rf "$work"
  exit "$status"
}
trap finish EXIT

if [[ "${1:-}" == "--from" ]]; then
  source_dir="${2:?$usage}"
elif [[ $# -eq 1 ]]; then
  bucket="${BACKUP_BUCKET:-}"
  if [[ -z "$bucket" && -f .env ]]; then
    bucket="$(sed -n 's/^BACKUP_BUCKET=//p' .env | tail -n 1)"
  fi
  : "${bucket:?BACKUP_BUCKET is not set (environment or .env)}"
  log "downloading gs://$bucket/backups/$1/"
  gcloud storage cp "gs://$bucket/backups/$1/*" "$work/"
  source_dir="$work"
else
  echo "$usage" >&2
  exit 2
fi

for name in db.dump filedata.tar.gz; do
  [[ -f "$source_dir/$name" ]] || { echo "[restore] missing $source_dir/$name" >&2; exit 2; }
done

log "stopping api, worker, solver-worker and scheduler"
stopped=true
docker compose stop api worker solver-worker scheduler

# Empty the schema first, so the dump alone defines it. `pg_restore --clean` drops only the
# objects in the dump: tables added by later migrations would stay, and their foreign keys
# would stop older tables from being dropped (review of PR #32, REQ-DP-044).
log "emptying the database schema"
# shellcheck disable=SC2016 # expanded inside the db container
docker compose exec -T db sh -c \
  'psql -v ON_ERROR_STOP=1 -q -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"'

log "restoring the database"
# shellcheck disable=SC2016 # expanded inside the db container
docker compose exec -T db sh -c \
  'pg_restore --exit-on-error --no-owner -U "$POSTGRES_USER" -d "$POSTGRES_DB"' \
  < "$source_dir/db.dump"

log "restoring uploaded files"
docker compose run --rm --no-deps -T --entrypoint sh api \
  -c 'find /data -mindepth 1 -delete && tar xzf - -C /data' \
  < "$source_dir/filedata.tar.gz"

# A backup from an older version has an older schema: migrate before the application starts.
log "applying migrations to the restored database"
docker compose run --rm --no-deps migrate

log "starting api, worker, solver-worker and scheduler"
docker compose up --detach --wait --no-deps api worker solver-worker scheduler
stopped=false

log "restored backup of commit $(cat "$source_dir/DEPLOYED_COMMIT" 2>/dev/null || echo unknown)"
