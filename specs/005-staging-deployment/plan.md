# Implementation Plan: Staging Deployment

**Branch**: `005-staging-deployment` | **Date**: 2026-12-03 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/005-staging-deployment/spec.md`

**Status**: Approved (2026-12-03)

## Summary

Run the existing Compose stack on one Google Cloud VM (ADR-012) behind Caddy for HTTPS. A
short production override (`deploy/compose.prod.yaml`) adds Caddy, takes images from GHCR,
clears the published ports of `api` and `frontend`, and enforces secure cookies and disabled
dummy jobs. nginx learns to trust Caddy's fixed address for the client address, so the
per-address sign-in limit still sees the browser (spec 004 research R5 gets a second hop).
A GitHub Actions workflow builds the images on every merge to `main` (or by hand), deploys
them over SSH with `docker compose up --wait` (migrations first), and smoke-tests the instance
over HTTPS. A nightly workflow takes a consistent backup of PostgreSQL and `filedata` into a
Cloud Storage bucket with 7-day retention and opens an issue if it fails. A Cloud Monitoring
uptime check e-mails the team when the instance is down. Team members reach the VM with their
own Google identity (OS Login). The VM itself is created once by the project owner from
documented `gcloud` commands.

## Technical Context

**Language/Version**: YAML (Docker Compose, GitHub Actions), Caddyfile, nginx configuration,
Bash for the three operator scripts; Python 3.13 / pytest for the tests. No application code
changes.

**Primary Dependencies**: existing Docker Compose stack; **new runtime component: Caddy 2**
(`caddy:2`, Apache-2.0, decided in ADR-012). New CI-only GitHub Actions:
`docker/setup-buildx-action`, `docker/login-action`, `docker/build-push-action` (Apache-2.0),
`actions/delete-package-versions` (MIT). Google Cloud CLI on the VM (for backups) and on the
owner's machine (set-up). No new Python or npm dependencies.

**Storage**: unchanged schema (no migration). Named volumes `pgdata`, `filedata` and new
`caddy_data` on the VM's persistent disk; backups in a Cloud Storage bucket (europe-west3,
7-day lifecycle). See [data-model.md](data-model.md).

**Testing**: pytest contract tests on the resolved Compose configuration; pytest e2e tests on
a CI stack that includes Caddy (client address, backup and restore, failed migration);
`shellcheck` for the scripts; post-deployment smoke tests on the real instance from the
deploy workflow.

**Target Platform**: Google Compute Engine `e2-standard-2` (2 vCPU, 8 GB, x86_64), Ubuntu
24.04 LTS, Docker Engine with the Compose plugin (2.24 or later for `!reset`), europe-west3.

**Project Type**: Web application (`backend/` + `frontend/`) plus deployment configuration
(`deploy/`, `.github/workflows/`).

**Performance Goals**: a merge is live within 20 minutes (SC-002); an outage is reported within
30 minutes (SC-005, uptime check every 5 minutes); a restore takes under 1 hour (SC-004).

**Constraints**: zero cost to any personal card (the trial is never upgraded; GitHub Packages
budget USD 0); configuration only from environment variables and the GitHub Environment
secrets; no secrets in git; the instance ends with the trial on 2027-03-03; the mid-term demo
on 2026-12-16 runs on it.

**Scale/Scope**: one instance, tens of users; 1 override file, 1 Caddyfile, 3 scripts
(`deploy.sh`, `backup.sh`, `restore.sh`), 2 workflows (`deploy-staging.yml`,
`backup-staging.yml`), 1 nginx change, 4 test files, README and spec 004 research update.

No open NEEDS CLARIFICATION items; all are resolved in [research.md](research.md) (R1–R12).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle / constraint | Status | How this plan complies |
| --- | --- | --- |
| I. Spec-anchored | PASS | Approved spec 005 with REQ-DP-IDs; tests, commits and the pull request reference them. The client-address change updates spec 004 research R5 in the same pull request. |
| II. Test-first | PASS | Contract and e2e tests (research R8) are written and seen failing before the override, Caddyfile, nginx change and scripts. Coverage of the Python code is unchanged (no application code). No simulation feature, so no reference case. |
| III. Human-governed AI | PASS | Spec approved 2026-12-03; this plan waits for approval. The pull request comes from a branch in this repository and gets Claude Code Review and Copilot. |
| IV. Controlled AI in the product | N/A | No AI feature. |
| V. Modular, swappable | PASS | No backend module changes; FEBio untouched; the frontend still reaches the API only through the documented REST API and the same-origin proxy (ADR-009). |
| Python backend, TypeScript frontend | PASS | No application code. Operator scripts are Bash, like the existing shell steps in CI; they contain no product logic. |
| Everything runs in Docker | PASS | All services, including Caddy, run as containers; the VM only runs Docker and the Cloud CLI. |
| Jobs not in requests | PASS | Unchanged. |
| Open-source licences allowing commercial use | PASS | Caddy (Apache-2.0); Docker GitHub Actions (Apache-2.0); `actions/delete-package-versions` (MIT). Google Cloud services are hosting, not dependencies. |
| New frameworks need an ADR | PASS | Caddy and the hosting are covered by ADR-012 (PR #31). The GitHub Actions are CI tooling of the kind already used (`actions/checkout`, `astral-sh/setup-uv`, `dorny/paths-filter`) and are listed in ADR-012 required change 3. |
| No secrets in code | PASS | Secrets live in the VM's `.env` and the `staging` GitHub Environment; gitleaks keeps running; a contract test checks the override contains no secret values. |

Re-check after Phase 1 design: unchanged, all PASS.

## Project Structure

### Documentation (this feature)

```text
specs/005-staging-deployment/
├── spec.md
├── plan.md              # this file
├── research.md          # R1–R12
├── data-model.md        # deployment entities, VM layout, backup layout
├── quickstart.md        # one-time set-up, first deployment, validation per SC
├── contracts/
│   └── deployment.md    # files, scripts, workflows, variables, network addresses
├── checklists/
│   └── requirements.md
└── tasks.md             # /speckit-tasks (not created here)
```

### Source Code (repository root)

```text
compose.yaml                         # unchanged
.env.example                         # + production section (SITE_ADDRESS, CADDY_ADDRESS, ...)
deploy/
├── compose.prod.yaml                # production override (research R1)
├── compose.ci.yaml                  # CI variant: local builds, SITE_ADDRESS=http://localhost
├── Caddyfile                        # research R2
└── scripts/
    ├── deploy.sh                    # research R5
    ├── backup.sh                    # research R9
    └── restore.sh                   # research R9
frontend/
├── nginx.conf                       # + set_real_ip_from / real_ip_header (research R3)
└── Dockerfile                       # + ENV TRUSTED_PROXY_ADDRESS=10.231.250.11
.github/workflows/
├── deploy-staging.yml               # build, push, deploy, smoke test, prune (R4–R6)
├── backup-staging.yml               # nightly backup, issue on failure (R9)
└── backend-ci.yml                   # + shellcheck; e2e job also starts the Caddy variant
backend/tests/
├── contract/test_deploy_config.py   # resolved Compose configuration (R8)
└── e2e/
    ├── test_deploy_proxy.py         # client address through Caddy and nginx
    ├── test_backup_restore.py       # backup.sh / restore.sh round trip
    └── test_failed_migration.py     # failed migration stops the deployment
specs/004-user-auth/research.md      # R5 updated for the second proxy
specs/001-backend-foundation/contracts/configuration-and-logs.md  # new variables
README.md                            # "Staging" section: address, accounts, deploy, restore, access
```

**Structure Decision**: deployment files live in a new top-level `deploy/` directory next to
`compose.yaml`, so the stack definition stays at the root and the production differences are
in one place. Tests stay in `backend/tests/`, where the existing Compose e2e tests are.

## Design Overview

### Request flow

```text
browser ──HTTPS──▶ caddy (10.231.250.11, :443)  ── sets X-Forwarded-For = browser
                     │  ignores X-Forwarded-* sent by the browser
                     ▼
                  frontend / nginx (10.231.250.10, :8080)
                     │  real_ip from 10.231.250.11 only → $remote_addr = browser
                     │  X-Forwarded-For = $remote_addr
                     ▼  /api/
                  api / uvicorn (:8000, not published)
                     FORWARDED_ALLOW_IPS = 10.231.250.10 → client = browser
```

### Deployment

```text
merge to main / manual dispatch
  └─ deploy-staging.yml (concurrency: deploy-staging, environment: staging)
       ├─ build + push ghcr.io/<owner>/febio-{backend,frontend}:sha-<commit>, :staging
       ├─ scp compose.yaml, deploy/compose.prod.yaml, deploy/Caddyfile → /opt/febio/
       ├─ ssh deploy.sh sha-<commit> <commit>
       │    prune images → free space ≥ 5 GiB → login (job token) → pull
       │    → up -d --wait (migrate first) → logout → DEPLOYED_COMMIT
       ├─ smoke: HTTPS health, HTTP→HTTPS redirect, internal ports closed
       └─ keep 2 newest package versions
```

### Backups

```text
backup-staging.yml (02:30 UTC daily, or by hand)
  └─ ssh backup.sh
       stop api worker scheduler → pg_dump + tar filedata → start (trap)
       → gs://<bucket>/backups/<timestamp>/   (bucket lifecycle: delete after 7 days)
  on failure: open/comment issue "Staging backup failed" (label ops)
```

### Monitoring

Cloud Monitoring uptime check on `https://<domain>/api/v1/health` every 5 minutes; alert
policy → e-mail channel per team member.

## Requirement-to-Test Traceability

| Requirement | Test |
| --- | --- |
| REQ-DP-001, 002, 003 | deploy workflow smoke test (HTTPS health with certificate check, HTTP redirect); quickstart V1 |
| REQ-DP-004 | `test_deploy_config.py::test_req_dp_004_only_caddy_publishes_ports`; smoke test (internal ports closed) |
| REQ-DP-005 | `test_deploy_config.py::test_req_dp_005_secure_cookie_and_no_dummy_jobs` |
| REQ-DP-010, 011 | `test_deploy_proxy.py::test_req_dp_010_client_address_through_caddy`, `..._forged_header_ignored`; `test_deploy_config.py::test_req_dp_011_trusted_addresses_chain` |
| REQ-DP-020 | `test_deploy_config.py::test_req_dp_020_all_compose_services_present` |
| REQ-DP-021 | existing `test_stack_geometry.py` run against the CI Caddy stack; quickstart V2 |
| REQ-DP-030, 031, 034 | workflow definition review + `test_deploy_config.py::test_req_dp_034_deploy_workflow_concurrency` (parses the workflow YAML) |
| REQ-DP-032, 033 | `test_failed_migration.py` (or quickstart V4 if moved out of CI) |
| REQ-DP-035 | `deploy.sh` writes `DEPLOYED_COMMIT`; image tag `sha-<commit>`; quickstart V3 |
| REQ-DP-036 | deploy workflow smoke step (5-minute retry) |
| REQ-DP-040 | `test_deploy_config.py::test_req_dp_040_named_volumes`; `test_stack_resilience.py` |
| REQ-DP-041, 044 | `test_backup_restore.py`; quickstart V5 (restore onto a fresh VM before 2026-12-16) |
| REQ-DP-042 | bucket lifecycle rule (quickstart set-up, V6) |
| REQ-DP-043 | `backup-staging.yml` failure step; quickstart V6 (forced failure) |
| REQ-DP-050, 051 | uptime check and alert policy; quickstart V7 (stop `api`, wait for mail) |
| REQ-DP-052 | `test_deploy_config.py::test_req_dp_052_log_limits`; `test_deploy_scripts.py::test_req_dp_052_*` |
| REQ-DP-054 | `test_deploy_scripts.py::test_req_dp_054_*` |
| REQ-DP-053 | quickstart V3 (`docker compose logs api` shows JSON) |
| REQ-DP-060 | gitleaks; `test_deploy_config.py::test_req_dp_060_no_secrets_in_override` |
| REQ-DP-061, 062 | quickstart V8 (second member connects with OS Login and creates an account) |
| REQ-DP-063 | budget alerts (quickstart set-up) |
| REQ-DP-070, 071 | README review; existing `.env.example` / contract consistency checks, extended to the new variables |

## Implementation Order (input for `/speckit-tasks`)

1. **Tests first**: `test_deploy_config.py` (fails: no override yet), `test_deploy_proxy.py`,
   `test_backup_restore.py`, `test_failed_migration.py` (fail: no Caddy, no scripts).
2. **nginx real-IP** (`nginx.conf`, `Dockerfile` `ENV TRUSTED_PROXY_ADDRESS`) and spec 004
   research R5 update; existing `test_client_address.py` must stay green.
3. **Override, CI override and Caddyfile**; contract tests pass; CI e2e job starts the Caddy
   variant; proxy e2e tests pass.
4. **Scripts** `deploy.sh`, `backup.sh`, `restore.sh` with `shellcheck`; backup/restore and
   failed-migration e2e tests pass.
5. **Configuration docs**: `.env.example`, configuration contract (REQ-DP-071).
6. **Workflows** `deploy-staging.yml`, `backup-staging.yml`.
7. **One-time set-up by the project owner** (quickstart S1–S9): VM, IP, firewall, OS Login,
   bucket, service account, domain, budget alerts, `deploy` user, GitHub Environment.
8. **First deployment and validation** V1–V8, including the restore drill before 2026-12-16.
9. **README** "Staging" section.

Steps 1–6 and 9 are pull-request work; steps 7–8 need the project owner's Google Cloud access
and are done together with the team, following the quickstart.

## Risks

- **Real-IP module missing in the nginx image** → proxy e2e test fails; fallback: switch the
  frontend base image to one that has it (official nginx images do).
- **Compose recreates `api` before a failed `migrate`**: would leave the old API stopped.
  `test_failed_migration.py` checks it; if it fails, `deploy.sh` runs `migrate` alone first
  (`docker compose run --rm migrate`) and only then `up -d --wait`.
- **Let's Encrypt fails** (DNS not yet pointing to the VM, rate limits): set the A record
  before the first deployment; Caddy retries on its own; the smoke test fails visibly.
- **GitHub Actions minutes in the private repository**: image builds use the included compute
  budget; Docker layer caching (`type=gha`) keeps builds short. The owner sets an Actions
  budget so overage blocks instead of charging.
- **Trial ends 2027-03-03 or the credit runs out earlier**: budget alerts at USD 150 / 250;
  the backup and restore path is tested, so a move to a fallback host stays possible.
- **2 vCPUs shared by the whole stack**: fine for the web stack; revisit when FEBio runs
  (#21), per ADR-012.

## Complexity Tracking

No constitution violations to justify.
