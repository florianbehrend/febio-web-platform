---

description: "Task list for the Staging Deployment feature"
---

# Tasks: Staging Deployment

**Input**: Design documents from `specs/005-staging-deployment/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/deployment.md](contracts/deployment.md),
[quickstart.md](quickstart.md)

**Tests**: Required (constitution Principle II). In every phase, write the test tasks first,
run them and confirm they **fail** before the implementation tasks. Python test names start
with the REQ-ID (`def test_req_dp_004_only_caddy_publishes_ports`).

**Organization**: by user story (US1–US5 in spec.md). Tasks marked **(owner)** need the
Google Cloud project owner's access and follow the quickstart; all other tasks are
pull-request work.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: user story (US1–US5)
- Paths are relative to the repository root.

## Rules that apply to every task

- Follow [research.md](research.md) R1–R12 and ADR-012. No new dependency beyond those named
  in plan.md (Caddy 2, the listed GitHub Actions).
- `compose.yaml` stays unchanged; production differences go into `deploy/compose.prod.yaml`.
- Never commit a secret, an `.env`, an SSH key, a project ID or a personal e-mail address.
- Shell scripts: `#!/usr/bin/env bash`, `set -euo pipefail`, pass `shellcheck`.

---

## Phase 1: Setup

- [x] T001 Create the `deploy/` and `deploy/scripts/` directories with a short
  `deploy/README.md` that points to the README "Staging" section and to
  `specs/005-staging-deployment/contracts/deployment.md`
- [x] T002 Add a test helper `resolved_compose(*files)` in `backend/tests/conftest.py` that
  runs `docker compose -f … config --format json` from `REPO_ROOT` with `.env.example` as env
  file and returns the parsed JSON (reuse the pattern of
  `backend/tests/e2e/test_client_address.py::proxy_address`)

---

## Phase 2: Foundational (client address through two proxies)

Blocks US1: the trusted-address chain must exist before Caddy is put in front.

- [x] T003 Write `backend/tests/contract/test_nginx_real_ip.py`:
  `test_req_dp_011_nginx_trusts_only_trusted_proxy_address` reads `frontend/nginx.conf` and
  `frontend/Dockerfile` and asserts `set_real_ip_from ${TRUSTED_PROXY_ADDRESS};`,
  `real_ip_header X-Forwarded-For;`, no `real_ip_recursive on`, and
  `ENV TRUSTED_PROXY_ADDRESS=10.231.250.11`; run it, see it fail
- [x] T004 Add `set_real_ip_from ${TRUSTED_PROXY_ADDRESS};` and
  `real_ip_header X-Forwarded-For;` to the `server` block of `frontend/nginx.conf` (keep
  `proxy_set_header X-Forwarded-For $remote_addr;`), with a comment referencing research R3
- [x] T005 Add `ENV TRUSTED_PROXY_ADDRESS=10.231.250.11` to `frontend/Dockerfile`, next to
  `API_UPSTREAM`, with a comment ("Caddy's fixed address, spec 005 research R3")
- [x] T006 Check that the nginx image has the real-IP module:
  `docker run --rm nginxinc/nginx-unprivileged:1.30.6-alpine3.24 nginx -V 2>&1 | grep
  realip`; record the result in research.md R3 ("To verify")
- [x] T007 Update `specs/004-user-auth/research.md` R5 ("Client address"): in the deployment
  the chain is browser → Caddy → nginx → Uvicorn; nginx trusts only `TRUSTED_PROXY_ADDRESS`,
  Uvicorn only `PROXY_ADDRESS`; link spec 005
- [x] T008 Run the existing e2e test `backend/tests/e2e/test_client_address.py` locally
  (`docker compose up`): still green (local behaviour unchanged). 2026-12-11: 3 passed

**Checkpoint**: T003 passes; existing client-address e2e test passes.

---

## Phase 3: User Story 1 – Use the platform on the internet over HTTPS (P1) 🎯 MVP

**Goal**: the stack runs behind Caddy with only 80/443 published, secure cookies, no dummy
jobs, and the real client address.

**Independent test**: `docker compose -f compose.yaml -f deploy/compose.ci.yaml up` in CI;
contract and proxy e2e tests pass; on the VM, quickstart V1 and V2.

### Tests (write first, see them fail)

- [x] T009 [P] [US1] Write `backend/tests/contract/test_deploy_config.py` using T002's helper
  on `compose.yaml` + `deploy/compose.prod.yaml` (with `IMAGE_REPOSITORY=ghcr.io/example`,
  `SITE_ADDRESS=example.org` in the environment):
  - `test_req_dp_004_only_caddy_publishes_ports`: only `caddy` has `ports`, exactly 80 and
    443
  - `test_req_dp_005_secure_cookie_and_no_dummy_jobs`: `SESSION_COOKIE_SECURE=true` and
    `DUMMY_JOBS_ENABLED=false` on `migrate`, `api`, `worker`, `scheduler`
  - `test_req_dp_011_trusted_addresses_chain`: Caddy's `ipv4_address` is inside
    `STACK_SUBNET` and outside `STACK_IP_RANGE`; `frontend` env `TRUSTED_PROXY_ADDRESS` equals
    it; `api` env `FORWARDED_ALLOW_IPS` equals the frontend's `ipv4_address`
  - `test_req_dp_020_all_compose_services_present`: every service of `compose.yaml` is in the
    resolved config, plus `caddy`
  - `test_req_dp_020_images_from_registry`: `migrate`, `api`, `worker`, `scheduler`,
    `frontend` have `image:` starting with `IMAGE_REPOSITORY` and no `build`
  - `test_req_dp_040_named_volumes`: `pgdata`, `filedata`, `caddy_data` are named volumes
  - `test_req_dp_052_log_limits`: every service has a logging limit
  - `test_req_dp_060_no_secrets_in_override`: `deploy/compose.prod.yaml` contains no
    `POSTGRES_PASSWORD` value, no `DATABASE_URL` value and no literal password-like strings
- [x] T010 [P] [US1] Write `backend/tests/e2e/test_deploy_proxy.py` (marker `e2e`, runs
  against the stack started with `deploy/compose.ci.yaml`, Caddy at
  `E2E_CADDY_URL`, default `http://localhost:8080`):
  - `test_req_dp_010_client_address_through_caddy`: sign in through Caddy with the run's own
    account; the `api` log line `sign_in_succeeded` has a `client_address` that is neither
    Caddy's (`CADDY_ADDRESS`) nor nginx's (`PROXY_ADDRESS`) address, that is, the address
    Caddy saw (the Docker host gateway)
  - `test_req_dp_011_forged_forwarded_header_ignored`: the same with header
    `X-Forwarded-For: 203.0.113.7`; the logged address is not `203.0.113.7`
  - `test_req_dp_001_health_through_caddy`: `GET /api/v1/health` through Caddy answers 200
  - `test_req_dp_004_api_port_not_published`: connecting to `localhost:8000` fails
- [x] T011 [US1] Run T009 and T010; confirm they fail (files do not exist yet)

### Implementation

- [x] T012 [US1] Create `deploy/Caddyfile`: site `{$SITE_ADDRESS}`, `reverse_proxy
  frontend:8080`, `header Strict-Transport-Security "max-age=31536000"` (browsers honour it
  only over HTTPS); nothing else, nginx already compresses (research R2)
- [x] T013 [US1] Create `deploy/compose.prod.yaml` (research R1, contract "Files"):
  `image: ${IMAGE_REPOSITORY}/febio-backend:${IMAGE_TAG:-staging}` on `migrate`, `api`,
  `worker`, `scheduler` and `…/febio-frontend:${IMAGE_TAG:-staging}` on `frontend`;
  `ports: !reset []` on `api` and `frontend`; `SESSION_COOKIE_SECURE: "true"` and
  `DUMMY_JOBS_ENABLED: "false"` on all backend services; `TRUSTED_PROXY_ADDRESS:
  ${CADDY_ADDRESS:-10.231.250.11}` on `frontend`; service `caddy` (`caddy:2`, ports
  `80:80`, `443:443`, `443:443/udp`, `ipv4_address: ${CADDY_ADDRESS:-10.231.250.11}`,
  volumes `./Caddyfile:/etc/caddy/Caddyfile:ro`, `caddy_data:/data`, `caddy_config:/config`,
  env `SITE_ADDRESS`, `depends_on: frontend`, `restart: unless-stopped`); `logging: driver:
  local, options: max-size 10m, max-file 3` on every service; volumes `caddy_data`,
  `caddy_config`
- [x] T014 [US1] Create `deploy/compose.ci.yaml`: same as T013 but `build:` (no `image:`
  change), Caddy published as `8080:80`, `SITE_ADDRESS=http://localhost`,
  `SESSION_COOKIE_SECURE` left as in `.env.example` (plain HTTP in CI); document in a header
  comment why it differs
- [x] T015 [US1] Run `docker compose -f compose.yaml -f deploy/compose.prod.yaml config` and
  T009; all contract tests pass
- [x] T016 [US1] Extend the `e2e` job in `.github/workflows/backend-ci.yml`: after the
  existing e2e tests and `docker compose down -v`, start
  `docker compose -f compose.yaml -f deploy/compose.ci.yaml up -d --build --wait`, run
  `pytest -m e2e tests/e2e/test_deploy_proxy.py tests/e2e/test_stack_geometry.py` with
  `E2E_BASE_URL` pointing through Caddy, show logs on failure, tear down; add `deploy/**` to
  the `backend` path filter
- [x] T017 [US1] Run T010 locally with the CI override; all pass. 2026-12-11:
  `test_deploy_proxy.py` and `test_stack_geometry.py` through Caddy, 10 passed, none skipped

**Checkpoint**: US1 complete in CI. On the VM it is validated with quickstart V1/V2 after US2.

---

## Phase 4: User Story 2 – Deploy a new version without manual steps (P1)

**Goal**: merge → images in GHCR → deployed with migrations first → smoke-tested.

**Independent test**: run `deploy-staging.yml` by hand; quickstart V3, V4, V9.

### Tests (write first)

- [x] T018 [P] [US2] Write `backend/tests/contract/test_deploy_workflow.py`, parsing
  `.github/workflows/deploy-staging.yml` with PyYAML:
  - `test_req_dp_030_triggers`: `push` on `main` and `workflow_dispatch` with input `ref`
  - `test_req_dp_034_deploy_workflow_concurrency`: `concurrency.group == "deploy-staging"`
    and `cancel-in-progress` false; `backup-staging.yml` uses the same group
  - `test_req_dp_036_smoke_step`: a step calls `/api/v1/health` over `https://` with a retry
    budget of at least 300 seconds
  - `test_req_dp_060_secrets_only_from_environment`: SSH key and known hosts come from
    `secrets.*`, the job uses `environment: staging`
- [x] T019 [P] [US2] Write `backend/tests/e2e/test_failed_migration.py` (marker `e2e`):
  with the stack up, add a temporary Alembic revision file that raises, rebuild the backend
  image under a test tag, run `docker compose … up -d --wait` with it; assert a non-zero exit,
  `migrate` exited non-zero, and `GET /api/v1/health` of the running (old) `api` still answers
  200 (REQ-DP-032, REQ-DP-033); remove the revision and image afterwards. If it cannot run
  within the e2e job's time, mark it `skip` with a reason and keep quickstart V4 as the check
- [x] T020 [US2] Run T018 and T019; confirm they fail

### Implementation

- [x] T021 [US2] Create `deploy/scripts/deploy.sh <image-tag>` (contract "Scripts"): read the
  registry token from stdin, `docker login ghcr.io -u "$GHCR_USER" --password-stdin`, export
  `IMAGE_TAG`, `docker compose -f compose.yaml -f compose.prod.yaml pull`, `up -d --wait
  --remove-orphans`, `docker logout ghcr.io` (also on failure, `trap`), write the commit to
  `DEPLOYED_COMMIT`, `docker image prune -af --filter "until=168h"`; print `[deploy]` lines.
  If T019 shows that `api` is replaced before a failed `migrate`, run
  `docker compose … run --rm migrate` before `up` instead
  (Changed for issue 189: the clean-up runs before the pull and keeps only images in use and
  those of `DEPLOYED_COMMIT`, REQ-DP-052; then the free disk space is checked, REQ-DP-054.)
- [x] T022 [US2] Create `.github/workflows/deploy-staging.yml` (contract "Workflows",
  research R4–R6): triggers, concurrency, `environment: staging` with URL, permissions
  `contents: read, packages: write`; job steps: checkout `ref`; `docker/setup-buildx-action`;
  `docker/login-action` to GHCR with `GITHUB_TOKEN`; two `docker/build-push-action` runs
  (`backend/`, `frontend/`, `platforms: linux/amd64`, tags `sha-<sha>` and `staging`,
  `cache-from/to: type=gha`); write the SSH key and known hosts from secrets to `~/.ssh`;
  `scp` `compose.yaml`, `deploy/compose.prod.yaml`, `deploy/Caddyfile` and
  `deploy/scripts/` to `deploy@$STAGING_HOST:/opt/febio/`; `ssh … 'cd /opt/febio &&
  GHCR_USER=… ./scripts/deploy.sh sha-<sha>'` with `GITHUB_TOKEN` on stdin; smoke tests
  (research R6: HTTPS health with retries up to 300 s, `http://` redirects to `https://`,
  ports 8000/4200/5432/6379 closed via `nc -z -w 5` expecting failure); then
  `actions/delete-package-versions` with `min-versions-to-keep: 2` for both packages. Pin
  every action to a version tag
- [x] T023 [US2] Add `shellcheck deploy/scripts/*.sh` as a step of the `lint` job in
  `.github/workflows/backend-ci.yml`
- [x] T024 [US2] Run T018 (and T019 if not skipped); all pass

**Checkpoint**: workflows and scripts merged; first real deployment happens in Phase 8.

---

## Phase 5: User Story 3 – Data survives restarts and can be restored (P1)

**Goal**: consistent nightly backups in Cloud Storage for 7 days; tested restore.

**Independent test**: `test_backup_restore.py` in CI; quickstart V5, V6.

### Tests (write first)

- [x] T025 [P] [US3] Write `backend/tests/e2e/test_backup_restore.py` (marker `e2e`, local
  stack): sign in, create a setup, upload `tests/fixtures` STEP file, wait for the preview;
  run `deploy/scripts/backup.sh --to <tmpdir>` (local target instead of the bucket); check
  `db.dump`, `filedata.tar.gz`, `DEPLOYED_COMMIT` exist and that `api`, `worker`, `scheduler`
  are running again (`test_req_dp_041_backup_consistent_and_services_restarted`); then
  `docker compose down -v`, `up -d --wait`, `deploy/scripts/restore.sh --from <tmpdir>`;
  sign in with the same account and check the setup, geometry file and preview
  (`test_req_dp_044_restore_round_trip`)
- [x] T026 [P] [US3] Add to `test_deploy_workflow.py`:
  `test_req_dp_043_backup_failure_opens_issue` (a step with `if: failure()` uses `gh issue`
  with label `ops` and title "Staging backup failed") and
  `test_req_dp_041_backup_schedule` (`cron: '30 2 * * *'` and `workflow_dispatch`)
- [x] T027 [US3] Run T025 and T026; confirm they fail

### Implementation

- [x] T028 [US3] Create `deploy/scripts/backup.sh [--to <dir>]` (research R9): find the
  Compose project from the working directory; `trap` that always runs `up -d --wait api
  worker scheduler`; `stop api worker scheduler`; `exec -T db pg_dump --format=custom -U
  "$POSTGRES_USER" "$POSTGRES_DB"` to `db.dump`; `tar czf filedata.tar.gz` of the `filedata`
  volume through `docker run --rm -v <project>_filedata:/data:ro alpine`; copy
  `DEPLOYED_COMMIT` (or `unknown`); without `--to`, upload to
  `gs://$BACKUP_BUCKET/backups/<UTC timestamp>/` with `gcloud storage cp` and remove the
  local temp dir
- [x] T029 [US3] Create `deploy/scripts/restore.sh <timestamp> | --from <dir>`: download
  (unless `--from`), `stop api worker scheduler`, `pg_restore --clean --if-exists
  --no-owner` into `db`, empty and refill the `filedata` volume from the archive, `up -d
  --wait`; print what was restored and from which commit
- [x] T030 [US3] Create `.github/workflows/backup-staging.yml` (contract "Workflows"):
  schedule `30 2 * * *` and `workflow_dispatch`, concurrency group `deploy-staging`,
  `environment: staging`, permissions `contents: read, issues: write`; SSH to the VM and run
  `./scripts/backup.sh`; on failure, open the issue "Staging backup failed" with label `ops`
  or comment on the open one (`gh issue list --label ops --search …`), linking the run
- [x] T031 [US3] Add `test_backup_restore.py` to the CI e2e run (T016's stack or the base
  stack); T025 and T026 pass

**Checkpoint**: backup and restore proven in CI; on the VM with quickstart V5/V6.

---

## Phase 6: User Story 4 – The team notices when the instance is down (P2)

**Goal**: uptime check and e-mail alert to every member.

**Independent test**: quickstart V7.

- [x] T032 [US4] Add the exact `gcloud monitoring uptime create` and alert-policy commands
  (or console steps) to quickstart S10 in `specs/005-staging-deployment/quickstart.md`, with a
  pointer from the README "Staging" section, with the 5-minute period and one e-mail channel
  per member
- [x] T033 [US4] (owner) Create the uptime check and alert policy (quickstart S10); one
  channel (owner) so far, members' channels are added with T036
- [ ] T034 [US4] (owner, team) Run quickstart V7 and record the date and result in the README

---

## Phase 7: User Story 5 – Operators work with their own access (P2)

**Goal**: own identities, no shared passwords, accounts via the CLI.

**Independent test**: quickstart V8; gitleaks green.

- [x] T035 [US5] Write the README "Staging" subsection "Access": OS Login with
  `gcloud compute ssh`, which IAM roles a member needs, how to revoke, the `deploy` user is
  for CI only, how to create/deactivate/list accounts with
  `docker compose -f compose.yaml -f compose.prod.yaml exec api python -m
  febio_platform.app.accounts …` (REQ-DP-061, REQ-DP-062)
- [x] T036 [US5] (owner) Grant team members the IAM roles (quickstart S7); create the `deploy`
  user, `/opt/febio/.env` and the GitHub Environment `staging` (S8, S9); add each member's
  e-mail channel to the alert policy (S10). 2026-12-11: owner confirmed S7 roles and alert
  channel for a team member; `deploy` / `.env` / Environment already in place from earlier
  set-up
- [x] T037 [US5] (team) Run quickstart V8 with a second member. 2026-12-11: member connected
  with `gcloud compute ssh febio-staging` (own Google identity) and created account `nikitas`
  with the accounts CLI

---

## Phase 8: First deployment and validation (owner + team)

- [x] T038 (owner) Quickstart S1–S6: budget alerts, static IP, VM, firewall, Docker, DNS A
  record for the Student Pack domain, backup bucket with 7-day lifecycle
- [x] T039 Run `deploy-staging.yml` by hand; create the first accounts; quickstart V1–V3.
  2026-12-11: owner confirmed several successful Deploy staging runs (latest #74);
  `https://febio-tum.tech` healthy. V1: HTTPS, HTTP→HTTPS, HSTS, ports 8000/4200/5432/6379
  closed. V2: Secure session cookie; sign-in as `nikitas`. V3: `DEPLOYED_COMMIT`
  `3b8db715…`, JSON api logs, all compose services healthy
- [ ] T040 Quickstart V4 (failed migration) unless T019 runs in CI
- [x] T041 Quickstart V5: restore onto a temporary VM **before 2026-12-16**; delete the
  temporary VM afterwards. 2026-12-11 ~15:09–15:27 local (~18 min): restored backup
  `2026-12-10T17-11-03Z` onto `febio-restore-test`, signed in and checked data, deleted the
  VM. Only `febio-staging` left running. README gaps noted in the README Staging section
- [ ] T042 Quickstart V6 (two nightly backups exist; forced failure opens the issue) and V9
  (merge goes live within 20 minutes)

---

## Phase 9: Polish & cross-cutting

- [x] T043 [P] Add a commented "Production (staging VM only)" section to `.env.example` with
  `SITE_ADDRESS`, `CADDY_ADDRESS`, `IMAGE_REPOSITORY`, `IMAGE_TAG`, `BACKUP_BUCKET` and the
  note that `SESSION_COOKIE_SECURE=true` and `DUMMY_JOBS_ENABLED=false` are forced by the
  override (REQ-DP-071)
- [x] T044 [P] Add the new variables (research R11 table) to
  `specs/001-backend-foundation/contracts/configuration-and-logs.md`, including
  `TRUSTED_PROXY_ADDRESS` (frontend) and the GitHub Environment secrets and variables
- [x] T045 Write the README "Staging" section (REQ-DP-070): address, how users get an account,
  deployed structure (`compose.yaml` + `deploy/compose.prod.yaml` + Caddy), how to deploy
  (merge or "Run workflow"), how to restore, how to reach the server, the trial end date
  (2027-03-03) and "never upgrade the trial"
- [x] T046 Update AGENTS.md "Repository layout" with `deploy/` and "Commands" with the deploy
  and backup workflows
- [x] T047 Run the full backend CI locally where possible (`ruff`, `mypy`, `lint-imports`,
  `pytest --cov`, `shellcheck`), then open the pull request "feat(deploy): staging
  deployment (REQ-DP-001 to REQ-DP-071)" that closes #23 and lists which quickstart
  validations are done and which still need the owner. The implementation was merged with
  "feat(deploy): staging deployment behind Caddy" (refs #23). 2026-12-11 on `main`: ruff,
  format, mypy, lint-imports (10 contracts kept), `alembic check` and shellcheck clean;
  pytest 944 passed with 96.1 % coverage. The one failure,
  `test_req_bf_053_process_call_outside_solver_adapter_fails`, is Windows-only (it expects a
  `/` in the path ruff prints) and passes in CI. #23 is closed by the validation pull request
  once Phase 8 is done

---

## Dependencies & execution order

- Phase 1 → Phase 2 → US1 (Phase 3) → US2 (Phase 4) → first deployment (Phase 8).
- US3 (Phase 5) depends on Phase 1 only for its scripts and tests; its workflow needs US2's
  SSH set-up conventions (same environment and user).
- US4 and US5 are documentation plus owner actions; they can run in parallel with US2/US3.
- Phase 8 needs the owner's set-up (T036, T038) and the merged pull request.
- Phase 9 documentation tasks can be done any time after US1.

## Parallel opportunities

- T009 and T010 (different test files); T018, T019, T025, T026 (different files).
- T043 and T044 (different docs).
- Owner tasks T033, T036, T038 run while the pull request is in review.

## Implementation strategy

1. **MVP (before 2026-12-16)**: Phases 1–5 in one pull request, then Phase 8 with the owner.
   The mid-term demo needs US1–US3 on the real VM, including the restore drill (T041).
2. Then US4/US5 owner steps and their validations (T033–T037).
3. Polish (Phase 9) is part of the same pull request where possible; README validation dates
   are filled in after Phase 8.
