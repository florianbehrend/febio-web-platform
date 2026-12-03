# Data Model: Staging Deployment

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

This feature adds no database tables and no migration. Its "data" is the state of the
deployment: what runs where, which version, and where the backups are.

## Staging instance

| Attribute | Value / source | Rules |
| --- | --- | --- |
| Public address | `SITE_ADDRESS` (Student Pack domain) | A record points to the VM's static IP; HTTPS only (REQ-DP-001 to 003) |
| Host | GCE VM `e2-standard-2`, europe-west3, Ubuntu 24.04 | Created once by the project owner (quickstart S1–S4) |
| Deployed commit | `/opt/febio/DEPLOYED_COMMIT`, image tag `sha-<commit>` | Written by `deploy.sh` after a successful `up --wait` (REQ-DP-035) |
| Configuration | `/opt/febio/.env` (mode 600, owner `deploy`) | Never in git (REQ-DP-060); variables listed in [contracts/deployment.md](contracts/deployment.md) |
| Ends | 2027-03-03 at the latest (trial) | No follow-up host planned (ADR-012) |

### Directory layout on the VM

```text
/opt/febio/
├── compose.yaml            # copied from the deployed commit
├── compose.prod.yaml       # copied from deploy/
├── Caddyfile               # copied from deploy/
├── scripts/                # deploy.sh, backup.sh, restore.sh from deploy/scripts/
├── .env                    # secrets and settings, created once by an operator
├── DEPLOYED_COMMIT         # commit SHA of the running version
├── DEPLOYED_TAG            # IMAGE_TAG=sha-<commit>, read by backup.sh and restore.sh
└── .deploy.lock            # flock: deploy, backup and restore never overlap
```

### Volumes (Docker, on the VM's persistent disk)

| Volume | Content | Backed up |
| --- | --- | --- |
| `pgdata` | PostgreSQL data | yes, as `pg_dump` |
| `filedata` | uploaded geometry files and previews | yes, as `tar.gz` |
| `caddy_data` | TLS certificates and ACME account | no (Caddy obtains new ones) |

Docker prefixes the names with the Compose project name (`febio_`), which `backup.sh` and
`restore.sh` read from `docker compose ls`/the project directory rather than hard-coding.

## Deployment

One run of `deploy-staging.yml`.

| Attribute | Source |
| --- | --- |
| Commit | `github.sha` or the `ref` input |
| Trigger | `push` to `main` or `workflow_dispatch` (actor recorded by GitHub) |
| Start, end, result | GitHub Actions run; failed step names the reason |
| Images | `ghcr.io/<owner>/febio-backend:sha-<commit>`, `…/febio-frontend:sha-<commit>` |

States: `queued` (waiting for a running deployment, REQ-DP-034) → `building` → `deploying`
→ `verifying` → `succeeded` | `failed`. A failure in `deploying` (for example a failed
migration) or `verifying` (health not reached within 5 minutes) fails the run
(REQ-DP-033, REQ-DP-036). There is no automatic rollback: the team redeploys a previous commit
by hand (`workflow_dispatch` with its SHA) if needed.

## Backup

One run of `backup-staging.yml`.

```text
gs://<BACKUP_BUCKET>/backups/<YYYY-MM-DDTHH-MM-SSZ>/
├── db.dump                 # pg_dump --format=custom
├── filedata.tar.gz         # contents of the filedata volume
└── DEPLOYED_COMMIT         # version the backup was taken from
```

| Rule | Requirement |
| --- | --- |
| Database and files are taken while `api`, `worker` and `scheduler` are stopped, so they show the same state | REQ-DP-041 |
| Objects older than 7 days are deleted by the bucket's lifecycle rule | REQ-DP-042 |
| A failed run opens or comments on the issue "Staging backup failed" (label `ops`) | REQ-DP-043 |
| A restore needs the same or a later application version than `DEPLOYED_COMMIT`; Alembic then upgrades the restored schema on the next start | REQ-DP-044 |

## Operator

A team member with access under their own identity.

| Access | Granted by | Revoked by |
| --- | --- | --- |
| SSH to the VM via OS Login (`roles/compute.osAdminLogin`) | project owner (IAM) | removing the IAM binding |
| Cloud console (`roles/viewer`, `roles/monitoring.editor`) | project owner | removing the binding |
| GitHub `staging` environment secrets | repository admin | repository settings |

The CI identity is a separate `deploy` user on the VM with one SSH key, stored only as the
`STAGING_SSH_KEY` secret.
