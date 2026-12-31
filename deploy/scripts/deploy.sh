#!/usr/bin/env bash
# Deploy one image tag on the staging VM (spec 005, research R5; contracts/deployment.md).
#
#   printf '%s' "$REGISTRY_TOKEN" | GHCR_USER=<user> ./scripts/deploy.sh <image-tag> <commit>
#
# Run in /opt/febio, next to compose.yaml, compose.prod.yaml and .env. Reads a short-lived
# registry token from stdin; no registry credential stays on the VM. Migrations run on their
# own first, with the new image; only if they succeed is the stack started with the new
# version. A plain `up` would already have removed the running api before a failing migrate
# (seen in CI), so a failed migration now leaves the running version untouched
# (REQ-DP-032, REQ-DP-033).
set -euo pipefail

log() { printf '[deploy] %s\n' "$*"; }

usage="usage: deploy.sh <image-tag> <commit>"
tag="${1:?$usage}"
# Required: the next clean-up finds the images of this version by their commit label.
commit="${2:?$usage}"
registry="ghcr.io"
export COMPOSE_FILE="${COMPOSE_FILE:-compose.yaml:compose.prod.yaml}"
export IMAGE_TAG="$tag"

# Deployment, backup and restore never run at the same time on the VM (REQ-DP-034).
exec 9>.deploy.lock
flock 9

logout_registry() { docker logout "$registry" >/dev/null 2>&1 || true; }
trap logout_registry EXIT

# Clean up before the pull: a full disk fails the pull, so a clean-up at the end would never run
# (issue 189). Images in use stay, and so do those of the last deployed version, which backup.sh
# and restore.sh need (REQ-DP-052). Volumes are never touched.
log "disk usage before the clean-up"
docker system df
log "removing images of older versions"
deployed="$(cat DEPLOYED_COMMIT 2>/dev/null || echo none)"
docker image prune --all --force \
  --filter "label!=org.opencontainers.image.revision=$deployed" | tail -n 1

# Also when nothing has to be pulled: the database and the backup need the room (REQ-DP-054).
# /var/lib holds both /var/lib/docker and /var/lib/containerd; change it if one of them moves.
min_free_gib=5
free_kib="$(df -Pk /var/lib | awk 'NR == 2 { print $4 }')"
tenths=$(( free_kib * 10 / 1024 / 1024 )) # rounded down
free="$(( tenths / 10 )).$(( tenths % 10 )) GiB"
if (( free_kib < min_free_gib * 1024 * 1024 )); then
  echo "[deploy] FAILED: only $free of disk space are free," \
    "$min_free_gib GiB are needed. The running version was not changed." >&2
  exit 1
fi
log "$free of disk space are free"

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
log "done"
