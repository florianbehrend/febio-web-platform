# FEBio Web Platform

A web platform that lets product designers set up, queue and view finite-element simulations
of rubber components (such as O-ring seals) with the open-source solver FEBio, without being
simulation experts.

What the repository contains so far:

- **Backend foundation** (spec [001](specs/001-backend-foundation/spec.md)): a documented
  HTTP API, a health endpoint, a PostgreSQL database with migrations, and a job queue with
  workers.
- **Frontend foundation** (spec [002](specs/002-frontend-foundation/spec.md)): the Angular
  app with its theme.
- **Simulation input setup** (spec [003](specs/003-simulation-input-setup/spec.md)): upload a
  STEP or IGES model, name its parts, assign materials, enter fixations, movements, forces
  and contacts, set mesh sizes, and see whether the setup is ready for simulation.
- **User accounts** (spec [004](specs/004-user-auth/spec.md)): sign-in for every page and
  endpoint.
- **Administrators** (spec [013](specs/013-administrator-role/spec.md)): accounts with the
  administrator role create, reset, deactivate and reactivate accounts in the app, under
  "Administration", give the items of deactivated accounts and items without an owner a new
  owner, and see a record of what administrators did.

Meshing and running a simulation are not part of the platform yet.

## Prerequisites

- Docker Engine with Docker Compose v2 (`docker compose version`)
- git
- For running tests and checks outside Docker: [uv](https://docs.astral.sh/uv/) (it installs
  Python 3.13 itself)

## Run the backend

```bash
cp .env.example .env          # local-only placeholder values
docker compose up --build     # db, broker, migrate, api, worker, solver-worker, scheduler, frontend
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

Data lives in two Docker volumes: the database, and `filedata` (mounted as `/data`, the
`STORAGE_DIR`) with the uploaded model files and their 3D previews. Both survive a restart.
`docker compose down -v` removes both. To remove only the uploaded files, delete the setups
in the app (a file is removed with the last setup that uses it); do not empty the volume by
hand, because the database would still refer to the files.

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

The first administrator is named with a command; after that, administrators manage accounts
in the app (spec [013](specs/013-administrator-role/spec.md)):

```bash
docker compose exec api python -m febio_platform.app.accounts grant-admin \
  --sign-in-name anna@example.com     # revoke-admin takes the role back
```

An account that an administrator creates in the app gets a temporary password, which the
user must change at the first sign-in and which stops working after
`TEMPORARY_PASSWORD_VALID_DAYS` (default 7). The commands stay the way back in when no
administrator can sign in.

## Enter a simulation setup

After signing in, **Setups** lists the setups. **New setup** opens a workspace with six
steps: Geometry (upload a `.step`/`.stp` or `.igs`/`.iges` file, at most 50 MB), Materials,
Loads, Interactions, Mesh and Readiness. Every input is stored when it is entered; the chip
beside the setup's name shows "Ready" or how many things are left to fix. **Duplicate** in
the list copies a setup with all its inputs, for a variant. A walk through the O-ring
reference case is in
[quickstart.md](specs/003-simulation-input-setup/quickstart.md); note that the app runs on
port 4200 here.

Try a dummy job (sign in first; `curl` keeps the session cookie in `cookies.txt`):

```bash
curl -s -c cookies.txt -X POST http://localhost:8000/api/v1/auth/session \
  -H 'Content-Type: application/json' \
  -d '{"sign_in_name": "anna@example.com", "password": "<your password>"}'
curl -s -b cookies.txt -X POST http://localhost:8000/api/v1/jobs/dummy \
  -H 'Content-Type: application/json' -d '{"duration_seconds": 3}'
curl -s -b cookies.txt http://localhost:8000/api/v1/jobs/<job_id>
```

## Solver worker

FEBio 4.13 is built into the backend image (ADR-015) and runs only in the `solver-worker`
service, one simulation at a time, from its own `solver` queue. The `worker` service runs
everything else, so a geometry import never waits behind a simulation (spec 008).

- **At start** the solver worker runs FEBio on a one-element model. If FEBio is missing, does
  not end normally or is not the pinned version, the worker exits and its container stays
  unhealthy. `/api/v1/health` shows it as `solver_worker`, with the FEBio version; like
  `worker`, it is information only.
- **Limits**: `SOLVER_CPUS` and `SOLVER_MEMORY_LIMIT` limit the container (locally no CPU
  limit and 4 GB; on staging 1.5 CPUs and 3 GB), `SOLVER_THREADS` sets FEBio's threads (2),
  and `SOLVER_STALL_TIMEOUT_SECONDS` (600) stops a run whose time steps stop converging. A
  run also stops at its job's maximum run time. No FEBio process outlives its job, its pool
  process or its worker.
- **Check FEBio by hand** (needs `DUMMY_JOBS_ENABLED=true`, as in `.env.example`):

  ```bash
  docker compose exec api python -m febio_platform.app.solver_smoke
  ```

  It runs the smoke model through the solver queue, prints the job as JSON and exits with 0
  only if the reaction force is within 0.5 % of 0.02481 N. CI runs the same check.
- **Licences**: FEBio's licence (MIT) is in the image at `/opt/febio/LICENSE`; libgomp's and
  zlib's at `/usr/share/doc/libgomp1/copyright` and `/usr/share/doc/zlib1g/copyright`.
- **Staging**: every merge to `main` redeploys staging and so ends a running simulation; the
  nightly backup and a restore stop the solver worker too, and end a running simulation.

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
| Monitoring | Cloud Monitoring uptime check every 5 minutes; alert e-mail to every team member who has a notification channel in the alert policy (added per member with T036; set-up: [quickstart S10](specs/005-staging-deployment/quickstart.md)) |

**Access.** Each team member connects with their own Google identity (OS Login); the project
owner grants `roles/compute.osAdminLogin`, `roles/compute.viewer` and `roles/monitoring.editor`
(quickstart S7). Revoking one member removes only their access. The VM user `deploy` is for CI
only.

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
docker compose exec api python -m febio_platform.app.accounts grant-admin \
  --sign-in-name NAME                          # the first administrator (spec 013)
```

Once one administrator exists, accounts are managed in the app under "Administration".

**Restore a backup** (for example onto a temporary VM for the V5 drill, then delete that VM):

1. Create a temporary VM (same machine type and OS Login as staging; give it the staging VM
   service account so `restore.sh` can read the backup bucket; no need for the public IP or
   the `febio-web` firewall tag if you use an SSH tunnel).
2. Install Docker Engine and the Compose plugin; set `/etc/docker/daemon.json` to
   `{"log-driver": "local"}` (quickstart S4).
3. Copy `/opt/febio` from staging (`compose.yaml`, `compose.prod.yaml`, `Caddyfile`,
   `scripts/`, `.env`, `DEPLOYED_TAG`). The directory is readable only with `sudo`.
4. The backend and frontend images on GHCR are private: either `docker login ghcr.io`, or
   `docker save` the tagged images on staging and `docker load` them on the temporary VM.
   Postgres, Valkey and Caddy pull from public registries.
5. For a check over an SSH tunnel (plain HTTP), set `SITE_ADDRESS=:80` in the temporary
   `.env`. Session cookies stay `Secure` (forced by `compose.prod.yaml`); browsers accept
   them on `http://localhost`, so sign-in works through the tunnel.
6. Start the stack with the same files and images as staging, then restore:

```bash
cd /opt/febio
export COMPOSE_FILE=compose.yaml:compose.prod.yaml
export "$(cat DEPLOYED_TAG)"            # IMAGE_TAG of the copied deployment
docker compose up -d --wait
gcloud storage ls gs://<BACKUP_BUCKET>/backups/        # pick a timestamp (run on the VM)
./scripts/restore.sh <timestamp>
```

   `COMPOSE_FILE` and `IMAGE_TAG` must be set in that shell: without them Compose uses only
   `compose.yaml` (which expects `build:` trees that are not on the VM and has no Caddy) and
   falls back to the `:staging` tag, which is not present either. `restore.sh` sets both for
   its own process only.

7. Open the site (for example `gcloud compute ssh … --ssh-flag="-L 8080:localhost:80"` and
   browse `http://localhost:8080`), sign in with an account from that backup, then **delete
   the temporary VM**.

The one-time set-up (VM, domain, bucket, access, GitHub environment) and the validation
scenarios are in [quickstart.md](specs/005-staging-deployment/quickstart.md).

Which validation scenarios have run on staging, with dates and results, is recorded in
[tasks.md](specs/005-staging-deployment/tasks.md) (Phase 8); V4, V6, V7 and V9 are still open
(issue #23).

## Releases

What each version contains is in [CHANGELOG.md](CHANGELOG.md). A release is cut by pushing a
tag `vX.Y.Z` on a commit of `main`; the workflow publishes that commit's images under the
version, creates the GitHub release and deploys it to staging. The steps, the versioning rule
and what to do when a release fails are in [docs/releasing.md](docs/releasing.md) (spec 007).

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
uv run pytest -m e2e                         # needs the whole stack: docker compose up -d --build

cd ../frontend
npm ci
npm run check                                # lint, styles, format, types, API types, unit tests
npm run e2e                                  # Playwright against the production build
```

The full validation guides are the `quickstart.md` files of the specs, for example
[001](specs/001-backend-foundation/quickstart.md) and
[003](specs/003-simulation-input-setup/quickstart.md).

## How we work

- [Constitution](.specify/memory/constitution.md): principles every change must follow.
- [AGENTS.md](AGENTS.md): rules for coding agents (and a good summary for humans).
- [Architecture Decision Records](docs/adr/): why we chose FastAPI, Celery, PostgreSQL and the
  rest.
- Specs, plans and tasks live in [specs/](specs/). Every feature starts as a spec.
