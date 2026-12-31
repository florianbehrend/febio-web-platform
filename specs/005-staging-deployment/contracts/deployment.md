# Contract: Staging Deployment Interfaces

**Feature**: [../spec.md](../spec.md) | **Plan**: [../plan.md](../plan.md)

The interfaces operators and CI rely on. The application's REST API does not change
(`backend/openapi.json` stays as it is).

## Network

| Address / port | Service | Reachable from |
| --- | --- | --- |
| `<SITE_ADDRESS>:443` | `caddy` | internet (HTTPS) |
| `<SITE_ADDRESS>:80` | `caddy` | internet; only redirects to HTTPS and answers ACME challenges |
| VM `:22` | sshd (OS Login, keys only) | internet |
| `10.231.250.11` (`CADDY_ADDRESS`) | `caddy` inside `STACK_SUBNET` | stack network only |
| `10.231.250.10` (`PROXY_ADDRESS`) | `frontend` (nginx :8080) | stack network only |
| `api:8000`, `db:5432`, `broker:6379` | backend services | stack network only, never published |

Trust chain for the client address: nginx trusts `X-Forwarded-For` only from
`TRUSTED_PROXY_ADDRESS` (= `CADDY_ADDRESS`); Uvicorn trusts it only from
`FORWARDED_ALLOW_IPS` (= `PROXY_ADDRESS`).

## Files

| File | Purpose |
| --- | --- |
| `deploy/compose.prod.yaml` | Production override of `compose.yaml`: images from GHCR, `caddy` service, `ports: !reset []` on `api` and `frontend`, `SESSION_COOKIE_SECURE=true`, `DUMMY_JOBS_ENABLED=false`, log limits, `TRUSTED_PROXY_ADDRESS` for `frontend` |
| `deploy/compose.ci.yaml` | Same as production for CI e2e, but `build:` instead of `image:`, Caddy on `http://localhost:8080` (published), `SITE_ADDRESS=http://localhost` |
| `deploy/Caddyfile` | `{$SITE_ADDRESS} { reverse_proxy frontend:8080; header Strict-Transport-Security "max-age=31536000" }` |

Resolved configuration used everywhere (tests, VM):

```bash
docker compose -f compose.yaml -f deploy/compose.prod.yaml config --format json
```

## Scripts (`deploy/scripts/`, run on the VM in `/opt/febio`)

All scripts use `set -euo pipefail`, log one line per step, exit non-zero on failure and pass
`shellcheck`. All three take the lock `.deploy.lock` (`flock`), so they never run at the same
time. `deploy.sh` writes `DEPLOYED_TAG` (`IMAGE_TAG=sha-<commit>`); `backup.sh` and
`restore.sh` read it, so they use the images that are running.

| Script | Input | Effect | Exit code |
| --- | --- | --- | --- |
| `deploy.sh <image-tag> <commit>` | registry token on stdin; `.env` | log the disk usage → remove images that are neither in use nor of the last deployed version → stop if less than 5 GiB is free → `docker login ghcr.io` → `pull` → `up -d --wait db` → `run --rm --no-deps migrate` → `up -d --wait --remove-orphans` → `docker logout` → write `DEPLOYED_COMMIT` | 0 if all services are healthy; non-zero if disk space, pull, migration or health wait fails |
| `backup.sh` | `.env` (`BACKUP_BUCKET`) | stop `api`, `worker`, `scheduler` → `pg_dump` + `tar filedata` → start them (always, via `trap`) → upload to `gs://$BACKUP_BUCKET/backups/<timestamp>/` | 0 if uploaded; non-zero otherwise |
| `restore.sh <timestamp>` | `.env`, backup in the bucket (or `--from <dir>` for a local copy) | download → stop `api`, `worker`, `scheduler` → empty schema `public` → `pg_restore --exit-on-error` → replace `filedata` contents → `run --rm migrate` → `up -d --wait` | 0 if the stack is healthy afterwards; on failure the application services stay stopped |

## Workflows

### `deploy-staging.yml`

| Item | Value |
| --- | --- |
| Triggers | `push` to `main`; `workflow_dispatch` with input `ref` (default `main`) |
| Concurrency | `group: deploy-staging`, `cancel-in-progress: false` |
| Environment | `staging` (URL shown in the run = `vars.STAGING_URL`) |
| Permissions | `contents: read`, `packages: write` |
| Secrets (environment `staging`) | `STAGING_SSH_KEY`, `STAGING_SSH_KNOWN_HOSTS` |
| Variables (repository) | `STAGING_HOST`, `STAGING_URL`; repository level because the job's `if` is evaluated before environment variables are available |
| Success means | images pushed, `deploy.sh` exited 0, `https://<STAGING_URL>/api/v1/health` returned 200 within 5 minutes with a valid certificate, HTTP redirected to HTTPS, ports 8000/4200/5432/6379 closed from outside |

### `backup-staging.yml`

| Item | Value |
| --- | --- |
| Triggers | `schedule: '30 2 * * *'`; `workflow_dispatch` |
| Concurrency | `group: backup-staging` (own group: GitHub keeps only one pending run per group). Backup and deployment exclude each other on the VM with `flock` on `/opt/febio/.deploy.lock` |
| Permissions | `contents: read`, `issues: write` |
| On failure or cancellation | open the issue "Staging backup failed" (label `ops`) or comment on the open one |

## Configuration

New variables (also added to `.env.example` and
`specs/001-backend-foundation/contracts/configuration-and-logs.md`):

| Variable | Required | Default | Secret | Used by | Meaning |
| --- | --- | --- | --- | --- | --- |
| `SITE_ADDRESS` | production | — | no | caddy | Public host name; `http://localhost` in CI |
| `CADDY_ADDRESS` | no | `10.231.250.11` | no | caddy, frontend | Caddy's fixed address in `STACK_SUBNET`, outside `STACK_IP_RANGE` |
| `TRUSTED_PROXY_ADDRESS` | no | `10.231.250.11` | no | frontend (nginx) | Only sender whose `X-Forwarded-For` nginx accepts |
| `IMAGE_REPOSITORY` | production | — | no | override | `ghcr.io/<owner>` |
| `IMAGE_TAG` | no | `staging` | no | override | Set by `deploy.sh` |
| `BACKUP_BUCKET` | production | — | no | `backup.sh`, `restore.sh` | Cloud Storage bucket name |

Production values that differ from `.env.example`: a strong `POSTGRES_PASSWORD` and matching
`DATABASE_URL` (secret), `SESSION_COOKIE_SECURE=true`, `DUMMY_JOBS_ENABLED=false` (both also
forced by the override).

## Logs

Unchanged event names and format (ADR-004, spec 001 contract). Container logs use the
`local` driver with 10 MB x 3 files per service. Scripts write plain lines prefixed with
`[deploy]`, `[backup]` or `[restore]` to the workflow log.
