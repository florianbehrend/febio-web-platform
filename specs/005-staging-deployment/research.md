# Research: Staging Deployment

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Date**: 2026-12-03

The host, region, domain, registry and lifetime are decided in
[ADR-012](../../docs/adr/ADR-012-deployment-target.md). This file resolves how the deployment
is built on top of that. All sources were read on 2026-12-03.

## R1. Stack on the VM: `compose.yaml` plus one override

**Decision**: The VM runs the repository's `compose.yaml` unchanged, layered with
`deploy/compose.prod.yaml`. The override:

- replaces `build:` with `image: ghcr.io/<owner>/febio-backend:${IMAGE_TAG}` (and
  `febio-frontend`) on `migrate`, `api`, `worker`, `scheduler` and `frontend`;
- clears the published ports of `api` and `frontend` with `ports: !reset []` (Compose merges
  `ports` across files; checked in the ADR-012 spike: 2 published ports without the reset, 0
  with it);
- adds a `caddy` service (`caddy:2`, Apache-2.0) that publishes 80 and 443, has the fixed
  address `CADDY_ADDRESS` (default `10.231.250.11`, inside `STACK_SUBNET`, outside
  `STACK_IP_RANGE`) and a `caddy_data` volume for certificates;
- sets `SESSION_COOKIE_SECURE=true` and `DUMMY_JOBS_ENABLED=false` in the shared backend
  environment, overriding whatever `.env` says;
- sets Docker log rotation per service (`logging: driver: local`, 10 MB x 3 files).

**Rationale**: Driver 3 of ADR-012 (structure matches the documentation): the deployed system
is `compose.yaml` plus a short, reviewable diff. Tests can resolve exactly what runs with
`docker compose -f compose.yaml -f deploy/compose.prod.yaml config --format json`.

**Alternatives considered**: a separate `compose.prod.yaml` that copies everything (two
descriptions drift apart); profiles in `compose.yaml` (mixes local and production settings in
one file and still needs the port reset).

## R2. HTTPS with Caddy

**Decision**: `deploy/Caddyfile` with one site block `{$SITE_ADDRESS}` that does
`reverse_proxy frontend:8080` and adds `Strict-Transport-Security: max-age=31536000`. Caddy's
automatic HTTPS obtains and renews the Let's Encrypt certificate and redirects HTTP to HTTPS
(REQ-DP-002, REQ-DP-003). `SITE_ADDRESS` is the Student Pack domain on the VM; in CI it is
`http://localhost` (Caddy then serves plain HTTP and requests no certificate), so the same
Caddyfile is exercised by the e2e tests.

**Rationale**: no certificate tooling to run or schedule; Caddy keeps `Host` unchanged by
default, so the backend's `Origin` check (spec 004, `identity/internal/csrf.py`) still compares
browser origin and host correctly through both proxies.

**Alternatives considered**: certbot with nginx in the frontend container (renewal cron and
reload in an unprivileged container); Google's HTTPS load balancer (costs per hour, and
breaks the "one VM, compose.yaml" structure).

## R3. Client address through two proxies

**Decision**: Chain browser → Caddy → nginx (`frontend`) → Uvicorn (`api`).

- Caddy sets `X-Forwarded-For` to the peer address and, by default, ignores
  `X-Forwarded-*` values from incoming requests "to prevent spoofing"
  (<https://caddyserver.com/docs/caddyfile/directives/reverse_proxy>).
- nginx gets `set_real_ip_from ${TRUSTED_PROXY_ADDRESS}; real_ip_header X-Forwarded-For;`
  (module `ngx_http_realip_module`). Only for requests from Caddy's fixed address does
  `$remote_addr` become the forwarded browser address; nginx then keeps replacing
  `X-Forwarded-For` with `$remote_addr` as today.
- `TRUSTED_PROXY_ADDRESS` is a new environment variable of the frontend image with the
  default `10.231.250.11`; the production override sets it to `CADDY_ADDRESS`. Locally no
  container has that address (it is outside `STACK_IP_RANGE` and not assigned), so local
  behaviour does not change.
- `FORWARDED_ALLOW_IPS` of `api` stays `PROXY_ADDRESS` (spec 004 research R5).

**Rationale**: REQ-DP-010 and REQ-DP-011; each hop trusts exactly one fixed address. Spec 004
research R5 is updated in the same pull request to describe the second hop.

**Alternatives considered**: Caddy directly in front of `api` for `/api/` (two routing places
for the same paths, and ADR-009's same-origin proxy would no longer be the only one);
`FORWARDED_ALLOW_IPS` with both proxy addresses and Uvicorn parsing a two-entry header (Uvicorn
would trust the left-most untrusted entry, which nginx currently overwrites anyway).

**Verified (2026-12-03)**: `nginxinc/nginx-unprivileged:1.30.6-alpine3.24` contains the real-IP
module (`nginx -V` lists `--with-http_realip_module`).

## R4. Images: GHCR, private

**Decision**: A workflow builds `febio-backend` and `febio-frontend` for `linux/amd64` with
`docker/build-push-action` and the GitHub Actions cache, tags them `sha-<commit>` and `staging`,
and pushes them to GHCR as private packages with the job's `GITHUB_TOKEN` (`packages: write`).
After a successful deployment, `actions/delete-package-versions` keeps the 2 newest versions of
each package (the running one and the one before, for a manual rollback). The repository owner
sets the GitHub budget for Packages to USD 0 with "stop usage", so exceeding the 2 GB Pro quota
blocks pushes instead of charging.

The VM never stores a registry credential: the deploy job pipes its short-lived
`GITHUB_TOKEN` over SSH into `docker login ghcr.io --password-stdin`, pulls, and runs
`docker logout ghcr.io`.

**Rationale**: decided in ADR-012; estimated 400 MB per backend version, so 2 versions fit
easily into 2 GB. `docker/*` and `actions/delete-package-versions` are GitHub Actions maintained
by Docker and GitHub (Apache-2.0 / MIT), used only in CI.

**Alternatives considered**: building on the VM (no registry, but slower deploys on 2 vCPUs
and no published images for #24); public packages (free, but would publish the source code of
a private repository and cannot be made private again).

## R5. Deployment trigger and procedure

**Decision**: `.github/workflows/deploy-staging.yml`:

- **Trigger**: `push` to `main` (a merge; `main` is protected and pull requests need green CI
  before merging) and `workflow_dispatch` with an optional `ref` (REQ-DP-030, REQ-DP-031).
- **Concurrency**: `group: deploy-staging`, `cancel-in-progress: false`, so a second
  deployment waits (REQ-DP-034).
- **Environment**: GitHub Environment `staging` holds the secrets `STAGING_SSH_KEY` (private
  key of the `deploy` user on the VM) and `STAGING_SSH_KNOWN_HOSTS`. `STAGING_HOST` and
  `STAGING_URL` are repository variables, because the job-level `if` that skips the workflow
  until the VM exists cannot read environment variables.
- **Steps**: build and push (R4) → copy `compose.yaml`, `deploy/compose.prod.yaml` and
  `deploy/Caddyfile` with `scp` to `/opt/febio/` → run
  `deploy/scripts/deploy.sh <tag> <commit>` over SSH → smoke test over HTTPS (R6) → prune
  package versions.
- `deploy.sh` removes old images and checks the free disk space (below), logs in to GHCR,
  pulls, runs
  `docker compose -f compose.yaml -f compose.prod.yaml up -d --wait --remove-orphans`, logs
  out and writes the commit to `/opt/febio/DEPLOYED_COMMIT` (REQ-DP-035).

**Disk space** (changed on 2026-12-31, issue 189): the clean-up runs *before* the pull and keeps
only images that a container uses and those of `DEPLOYED_COMMIT` (label
`org.opencontainers.image.revision`, set by the build). The VM so holds at most the running and
the new version during a deployment, and the running and the previous one after it. Before, it
ran at the end and kept images for 7 days: a day with 12 merges filled the 30 GB disk, the pull
failed, and the script never reached the clean-up that would have helped. If less than 5 GiB is
free after the clean-up, the script stops before it changes anything (REQ-DP-054): the backend
image takes about 2 GB, and the database and the backup need room on the same disk. The space is
measured on `/var/lib`, which holds `/var/lib/docker` and `/var/lib/containerd` on the one disk
of the VM; if either moves to another disk, the check has to follow it. The commit is a required
argument, because the clean-up finds the images of the last version by it. The disk usage is
logged first, so the cause is visible in the run without access to the VM.

**Migrations**: `deploy.sh` first starts `db` alone (`up -d --wait db`; on the first deployment
of a VM nothing runs yet, and `--no-deps` would not start it), then runs
`docker compose run --rm --no-deps migrate` with the new image, and only if that succeeds
starts the new version with `up -d --wait`. CI showed that a plain `up` removes the running
`api` before a failing `migrate` has finished, so the instance would be down after a failed
migration. Alembic runs the upgrade in one PostgreSQL transaction,
so a failed migration leaves the schema as it was, and the running version keeps serving
(REQ-DP-032, REQ-DP-033). `test_failed_migration.py` checks exactly this step.

**Alternatives considered**: `workflow_run` after both CI workflows (two workflows to wait
for, and it runs for every branch); a pull-based agent on the VM (Watchtower: polls a
registry with stored credentials, and no deployment run for the team to look at).

## R6. Smoke test after deployment

**Decision**: the deploy job, from the GitHub runner (outside the VM):

1. `curl --fail https://<STAGING_URL>/api/v1/health` with retries for up to 5 minutes
   (REQ-DP-036); `curl` verifies the certificate, so an invalid certificate fails the job.
2. `curl -I http://<host>/` expects a redirect to `https://` (REQ-DP-003).
3. A TCP connection to ports 8000, 4200, 5432 and 6379 of the VM's public IP must fail
   (REQ-DP-004).

## R7. Health monitoring and alerts

**Decision**: a Google Cloud Monitoring **uptime check** on
`https://<domain>/api/v1/health` every 5 minutes, with an **alerting policy** that e-mails a
notification channel per team member (REQ-DP-050, REQ-DP-051; SC-005 ≤ 30 minutes). Created
once by the project owner with `gcloud` (quickstart). Cost: uptime checks have 1 million free
executions per project and month; an alerting policy costs USD 0.35 per month, paid from the
trial credit (<https://cloud.google.com/stackdriver/pricing>).

**Alternatives considered**: a GitHub Actions schedule every 15 minutes (about 2,900 runner
minutes a month in a private repository, which would use up most of the plan's included
Actions budget; schedules are also delayed under load); third-party uptime services (another
account with team members' e-mail addresses).

## R8. Tests (acceptance tests first)

**Decision**: new tests, written before the configuration they check:

- `backend/tests/contract/test_deploy_config.py` (runs in the "Tests and coverage" job; uses
  `docker compose ... config --format json`): only `caddy` publishes ports, and only 80 and
  443 (REQ-DP-004); `SESSION_COOKIE_SECURE` is true and `DUMMY_JOBS_ENABLED` false for all
  backend services (REQ-DP-005); Caddy's address is inside `STACK_SUBNET` and outside
  `STACK_IP_RANGE`, the frontend's `TRUSTED_PROXY_ADDRESS` equals it, and `api`'s
  `FORWARDED_ALLOW_IPS` equals the frontend address (REQ-DP-011); every service of
  `compose.yaml` is present (REQ-DP-020); `pgdata` and `filedata` are named volumes
  (REQ-DP-040); images come from the registry, not `build:`; every service has log limits
  (REQ-DP-052); no secret values in the override (REQ-DP-060).
- `backend/tests/e2e/test_deploy_proxy.py` (e2e job, stack started with a CI override that
  builds images locally and runs Caddy with `SITE_ADDRESS=http://localhost`): a sign-in
  attempt through Caddy with a forged `X-Forwarded-For` logs the runner's address, not the
  forged one (REQ-DP-010, REQ-DP-011); health answers through Caddy; the API port is not
  published.
- `backend/tests/e2e/test_backup_restore.py`: creates a setup with an uploaded geometry, runs
  `deploy/scripts/backup.sh` against the local stack, removes the volumes, runs
  `deploy/scripts/restore.sh`, and checks that the account, setup, geometry file and preview
  are back (REQ-DP-041, REQ-DP-044).
- `backend/tests/e2e/test_failed_migration.py`: deploys a throw-away failing migration in a
  copy of the stack, checks that `up --wait` exits non-zero and the API of the old version
  still answers (REQ-DP-033). If this needs too much CI time, it becomes a documented manual
  check in the quickstart.
- Post-deployment smoke tests (R6) cover REQ-DP-001 to REQ-DP-004 and REQ-DP-036 on the real
  instance.

Shell scripts are checked with `shellcheck` in CI (preinstalled on GitHub's Ubuntu runners).

## R9. Backups

**Decision**: `.github/workflows/backup-staging.yml`, scheduled nightly at 02:30 UTC and
startable by hand, runs `deploy/scripts/backup.sh` on the VM over SSH:

1. stop `api`, `worker` and `scheduler` (database and broker keep running), so the dump and
   the archive show the same state (ADR-012, review of PR #31); a running job is stopped
   within the worker's 30-second grace period and later marked lost by the reconciler
   (spec 001);
2. `pg_dump --format=custom` from the `db` container and `tar` of the `filedata` volume with
   a throw-away container;
3. start the three services again (`up -d --wait`), also when step 2 failed (shell `trap`);
4. upload `db.dump`, `filedata.tar.gz` and `DEPLOYED_COMMIT` to
   `gs://<BACKUP_BUCKET>/backups/<UTC timestamp>/` with `gcloud storage cp`, using the VM's
   service account, which has `roles/storage.objectAdmin` on that bucket only.

`deploy.sh` records the running tag in `DEPLOYED_TAG`; `backup.sh` and `restore.sh` read it, so
`run` and the restart use the images that are on the VM (without it, `compose.prod.yaml` would
fall back to `:staging`, which is never pulled; review of PR #32). The backup workflow has its
own concurrency group (`backup-staging`): GitHub keeps only one pending run per group, so a
shared group could cancel a queued backup. Instead, `deploy.sh`, `backup.sh` and `restore.sh`
exclude each other on the VM with `flock` on `.deploy.lock`, and the failure issue is also
opened when a backup run is cancelled.

The bucket (europe-west3) has a lifecycle rule that deletes objects older than 7 days
(REQ-DP-042). If the workflow fails, a step opens (or comments on) a GitHub issue labelled
`ops` titled "Staging backup failed", so every repository watcher is notified (REQ-DP-043).
Cost: one run of about 2 minutes a day.

`deploy/scripts/restore.sh <timestamp>` downloads a backup, stops the application services,
empties the schema `public` and restores the database with `pg_restore` (so tables of later
migrations cannot block it), restores the files into `filedata`,
and starts the stack.

**Alternatives considered**: a cron job on the VM (a failure stays on the VM unless an agent
ships logs to an alert); disk snapshots of the VM (no separate file, harder to restore on
another host, and not consistent without stopping the services anyway).

## R10. Access and secrets

**Decision**:

- Team members reach the VM with **OS Login**: the project owner grants each member
  `roles/compute.osAdminLogin` (and `roles/compute.viewer`); members connect with
  `gcloud compute ssh` and their own Google identity (REQ-DP-061). No shared accounts or
  passwords; revoking one member removes only their access.
- CI uses a dedicated `deploy` user with one SSH key that may only use Docker; its private key
  is a secret of the `staging` GitHub Environment. Port 22 accepts keys only (OS Login
  default).
- Secrets on the VM: `/opt/febio/.env` (mode 600, owner `deploy`), with a strong
  `POSTGRES_PASSWORD` and the matching `DATABASE_URL`. It is created once from
  `.env.example`; it is never in the repository (REQ-DP-060).
- Budget alerts at USD 150 and 250 on the trial's billing account; nobody upgrades the trial
  (REQ-DP-063).
- Accounts on the instance:
  `docker compose ... exec api python -m febio_platform.app.accounts create ...`, run by an
  operator over SSH (REQ-DP-062).

## R11. New configuration

| Name | Where | Default | Secret | Meaning |
| ---- | ----- | ------- | ------ | ------- |
| `SITE_ADDRESS` | VM `.env`, Caddy | — (required in production) | no | Public host name of the instance; `http://localhost` in CI |
| `CADDY_ADDRESS` | VM `.env`, override | `10.231.250.11` | no | Caddy's fixed address in `STACK_SUBNET`, outside `STACK_IP_RANGE` |
| `TRUSTED_PROXY_ADDRESS` | frontend image | `10.231.250.11` | no | The only address nginx accepts `X-Forwarded-For` from |
| `IMAGE_TAG` | set by `deploy.sh` | `staging` | no | Image tag to run |
| `IMAGE_REPOSITORY` | VM `.env`, override | — | no | `ghcr.io/<owner>` |
| `BACKUP_BUCKET` | VM `.env`, `backup.sh` | — | no | Cloud Storage bucket for backups |

GitHub Environment `staging`: secrets `STAGING_SSH_KEY`, `STAGING_SSH_KNOWN_HOSTS`;
repository variables `STAGING_HOST`, `STAGING_URL` (a job-level `if` cannot read environment
variables, review of PR #32). All go into `.env.example` (commented, production
section) and `specs/001-backend-foundation/contracts/configuration-and-logs.md` (REQ-DP-071).

## R12. VM set-up (one-time, by the project owner)

**Decision**: documented `gcloud` commands in the quickstart and README, not automated:
static external IP in europe-west3; VM `e2-standard-2`, Ubuntu 24.04 LTS (x86_64), 30 GB
balanced persistent disk, OS Login enabled, the backup service account attached; firewall
rules allowing 80 and 443 from anywhere and 22 (keys only); Docker Engine and the Compose
plugin from Docker's apt repository; `/etc/docker/daemon.json` with log rotation; the Student
Pack domain's A record pointing to the static IP.

**Rationale**: done once, by one person, in a trial that ends in three months; infrastructure
as code (Terraform) would be a new tool and ADR for little gain.

**Note on cost**: the static IP is charged only while not attached or above free limits; the
e2-standard-2, the disk, the IP, the uptime check, the alert policy and a few hundred MB in
Cloud Storage stay well under the USD 300 credit for 90 days (ADR-012 estimate about USD 65 a
month). Exact prices are checked in the console when the VM is created.
