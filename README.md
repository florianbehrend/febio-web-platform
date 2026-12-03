# FEBio Web Platform

A web platform that lets product designers set up, queue and view finite-element simulations
of rubber components (such as O-ring seals) with the open-source solver FEBio, without being
simulation experts.

This repository currently contains the **backend foundation** (spec
[001-backend-foundation](specs/001-backend-foundation/spec.md)): a documented HTTP API, a
health endpoint, a PostgreSQL database with migrations, and a job queue with workers. There is
no simulation logic and no frontend yet.

## Prerequisites

- Docker Engine with Docker Compose v2 (`docker compose version`)
- git
- For running tests and checks outside Docker: [uv](https://docs.astral.sh/uv/) (it installs
  Python 3.13 itself)

## Run the backend

```bash
cp .env.example .env          # local-only placeholder values
docker compose up --build     # db, broker, migrate, api, worker, scheduler, frontend
```

| What                    | Where                                    |
| ----------------------- | ---------------------------------------- |
| Frontend                | <http://localhost:4200>                  |
| API through the frontend (same origin, ADR-009) | <http://localhost:4200/api/v1/health> |
| API docs                | <http://localhost:8000/api/docs>         |
| OpenAPI description     | <http://localhost:8000/api/v1/openapi.json> |
| Health                  | <http://localhost:8000/api/v1/health>    |

Stop the stack with `docker compose down` (keeps data). Reset all data with
`docker compose down -v`.

## Create the first account

Every page and every API endpoint except health and sign-in needs a signed-in user
(spec [004-user-auth](specs/004-user-auth/spec.md)). There is no self-registration: an
administrator creates accounts with a command in the API container, which already has
`DATABASE_URL`:

```bash
docker compose exec api python -m febio_platform.app.accounts create \
  --sign-in-name anna@example.com --display-name "Anna Example"
# asks for the password twice (at least 12 characters, not the sign-in name)
```

In scripts and CI, pass the password on standard input instead (`-T` disables the terminal):

```bash
printf '%s\n' "$PASSWORD" | docker compose exec -T api python -m febio_platform.app.accounts \
  create --sign-in-name ci@example.com --display-name "CI user" --password-stdin
```

Passwords are never accepted as command-line arguments. `set-password`, `deactivate`,
`reactivate` and `list` work the same way; see
[account-cli.md](specs/004-user-auth/contracts/account-cli.md). Then sign in at
<http://localhost:4200>.

Try a dummy job (sign in first; `curl` keeps the session cookie in `cookies.txt`):

```bash
curl -s -c cookies.txt -X POST http://localhost:8000/api/v1/auth/session \
  -H 'Content-Type: application/json' \
  -d '{"sign_in_name": "anna@example.com", "password": "<your password>"}'
curl -s -b cookies.txt -X POST http://localhost:8000/api/v1/jobs/dummy \
  -H 'Content-Type: application/json' -d '{"duration_seconds": 3}'
curl -s -b cookies.txt http://localhost:8000/api/v1/jobs/<job_id>
```

## Staging instance

The platform runs on one Google Cloud VM (europe-west3) behind Caddy for HTTPS
([ADR-012](docs/adr/ADR-012-deployment-target.md), spec
[005-staging-deployment](specs/005-staging-deployment/spec.md)).

| What | Where / how |
| ---- | ----------- |
| Address | `https://<STAGING_URL>` (GitHub → Settings → Secrets and variables → Actions → Variables) |
| Runs until | 2027-03-03 at the latest (Google Cloud Free Trial; **never upgrade it to a paid account**) |
| Deployed structure | `compose.yaml` + [`deploy/compose.prod.yaml`](deploy/compose.prod.yaml) + Caddy ([`deploy/Caddyfile`](deploy/Caddyfile)): the same services as locally; only Caddy (80/443) is reachable |
| Deploy | automatic on every merge to `main`, or Actions → **Deploy staging** → *Run workflow* (optionally with a commit, tag or branch). Migrations run before the new version starts. |
| Which version runs | the latest successful *Deploy staging* run, or `cat /opt/febio/DEPLOYED_COMMIT` on the VM |
| Backups | nightly (*Backup staging*, 02:30 UTC) into a Cloud Storage bucket, kept 7 days; a failed backup opens an issue labelled `ops` |
| Monitoring | Cloud Monitoring uptime check every 5 minutes; e-mail to every team member |

**Access.** Each team member connects with their own Google identity (OS Login); the project
owner grants `roles/compute.osAdminLogin` and `roles/compute.viewer`. Revoking one member removes
only their access. The VM user `deploy` is for CI only.

```bash
gcloud compute ssh febio-staging --zone=europe-west3-a
cd /opt/febio
export COMPOSE_FILE=compose.yaml:compose.prod.yaml
docker compose ps                     # services and health
docker compose logs api --tail 50     # JSON logs
```

**User accounts** on the staging instance (users get theirs from a team member; there is no
self-registration):

```bash
docker compose exec api python -m febio_platform.app.accounts create \
  --sign-in-name NAME --display-name NAME      # also: deactivate, list
```

**Restore a backup** (for example onto a new VM after the first deployment there):

```bash
gcloud storage ls gs://<BACKUP_BUCKET>/backups/        # pick a timestamp
./scripts/restore.sh <timestamp>
```

The one-time set-up (VM, domain, bucket, access, GitHub environment) and the validation
scenarios are in [quickstart.md](specs/005-staging-deployment/quickstart.md).

## Run the checks

```bash
cd backend
uv sync
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run lint-imports
uv run pytest --cov                          # unit, contract and architecture tests
docker compose up -d db broker               # then, with DATABASE_URL/BROKER_URL pointing to them:
uv run pytest -m integration
```

The full validation guide is [quickstart.md](specs/001-backend-foundation/quickstart.md).

## How we work

- [Constitution](.specify/memory/constitution.md): principles every change must follow.
- [AGENTS.md](AGENTS.md): rules for coding agents (and a good summary for humans).
- [Architecture Decision Records](docs/adr/): why we chose FastAPI, Celery, PostgreSQL and the
  rest.
- Specs, plans and tasks live in [specs/](specs/). Every feature starts as a spec.
