#!/usr/bin/env bash
# Deploy one image tag on the staging VM (spec 005, research R5; contracts/deployment.md).
#
#   printf '%s' "$REGISTRY_TOKEN" | GHCR_USER=<user> ./scripts/deploy.sh <image-tag> [<commit>]
#
# Run in /opt/febio, next to compose.yaml, compose.prod.yaml and .env. Reads a short-lived
# registry token from stdin; no registry credential stays on the VM. Migrations run on their
# own first, with the new image; only if they succeed is the stack started with the new
# version. A plain `up` would already have removed the running api before a failing migrate
# (seen in CI), so a failed migration now leaves the running version untouched
# (REQ-DP-032, REQ-DP-033).
set -euo pipefail

log() { printf '[deploy] %s\n' "$*"; }

tag="${1:?usage: deploy.sh <image-tag> [<commit>]}"
commit="${2:-$tag}"
registry="ghcr.io"
export COMPOSE_FILE="${COMPOSE_FILE:-compose.yaml:compose.prod.yaml}"
export IMAGE_TAG="$tag"

# Deployment, backup and restore never run at the same time on the VM (REQ-DP-034).
exec 9>.deploy.lock
flock 9

logout_registry() { docker logout "$registry" >/dev/null 2>&1 || true; }
trap logout_registry EXIT

log "logging in to $registry"
docker login "$registry" --username "${GHCR_USER:?set GHCR_USER}" --password-stdin >/dev/null

log "pulling images for $tag"
docker compose pull --quiet

# `run --no-deps` does not start db, and on the first deployment of a VM nothing runs yet.
# Starting db alone leaves a running api untouched.
log "starting the database"
docker compose up --detach --wait db

log "applying migrations with the new image"
docker compose run --rm --no-deps migrate

log "starting the new version"
docker compose up --detach --wait --remove-orphans

printf '%s\n' "$commit" > DEPLOYED_COMMIT
# backup.sh and restore.sh read the tag, so they use the images that are running.
printf 'IMAGE_TAG=%s\n' "$tag" > DEPLOYED_TAG
log "running $commit"

log "removing images unused for 7 days"
docker image prune --all --force --filter "until=168h" >/dev/null
log "done"
