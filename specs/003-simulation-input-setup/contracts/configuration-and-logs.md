# Contract: Configuration and Log Events (additions of spec 003)

**Requirements**: REQ-SI-013, REQ-SI-014, REQ-SI-017, and the rules of spec 001
(REQ-BF-062 to REQ-BF-064, REQ-BF-070 to REQ-BF-073)

These are additions to
[spec 001's contract](../../001-backend-foundation/contracts/configuration-and-logs.md).
When implemented, the variables are added to `core.config.Settings`, `.env.example` and the
table in that file, as AGENTS.md requires.

## Environment variables

| Variable | Required | Default | Secret | Used by | Meaning |
|----------|----------|---------|--------|---------|---------|
| `STORAGE_DIR` | no | `/data` | no | api, worker | Directory for uploaded geometry files and previews. Must exist and be writable; api and worker must see the same directory. |
| `MAX_UPLOAD_BYTES` | no | `52428800` (50 MB) | no | api | Largest accepted geometry file (REQ-SI-013). Positive integer. |
| `GEOMETRY_IMPORT_MAX_RUNTIME_SECONDS` | no | `300` | no | api, worker | Maximum run time of the `geometry_import` job. Must not exceed `JOB_MAX_RUNTIME_LIMIT_SECONDS`. |

Frontend container (nginx):

| Variable | Default | Meaning |
|----------|---------|---------|
| `API_UPSTREAM` | `http://api:8000` | Where nginx forwards `/api/`. |

`client_max_body_size` in nginx is set above `MAX_UPLOAD_BYTES` (55 MB), so the backend's
own limit produces the readable error.

## Compose

- New named volume `filedata`, mounted at `/data` in `api` and `worker`. The image creates
  `/data` owned by the non-root `app` user.
- New service `frontend` (build `./frontend`, port `8080:8080`, depends on `api` healthy).

## Log events

Structured, `snake_case`, written with `structlog.get_logger(__name__)` (ADR-004). File
content, full request bodies and storage paths outside `STORAGE_DIR` are never logged.

| Event | Written by | Level | Extra fields | Requirement |
|-------|------------|-------|--------------|-------------|
| `geometry_upload_accepted` | api | info | `setup_id`, `geometry_id`, `format`, `size_bytes`, `request_id` | REQ-SI-014 |
| `geometry_upload_rejected` | api | warning | `setup_id`, `reason` (`unsupported_format`, `content_mismatch`, `too_large`, `empty`), `size_bytes` if known, `request_id` | REQ-SI-011 to REQ-SI-013 |
| `geometry_import_succeeded` | worker | info | `geometry_id`, `setup_id`, `body_count`, `duration_ms`, `job_id` | REQ-SI-015 |
| `geometry_import_failed` | worker | warning | `geometry_id`, `setup_id`, `reason` (`unreadable`, `no_solids`, `open_surfaces`, `internal`), `job_id` | REQ-SI-016, REQ-SI-028 |
| `geometry_deleted` | api, worker | info | `geometry_id` | REQ-SI-004, REQ-SI-018 |
| `setup_changed` | api | info | `setup_id`, `change` (for example `created`, `renamed`, `duplicated`, `deleted`, `material_assigned`, `fixation_set`, `contact_created`), `part_id` if any, `request_id` | REQ-SI-094 |
| `material_changed` | api | info | `material_id`, `change` (`created`, `updated`, `deleted`, `copied`), `request_id` | REQ-SI-036 |

The original file name is user input: it is logged only in `geometry_upload_accepted`,
truncated to 100 characters, with control characters removed.

Job status changes of the import (`queued → running → succeeded/failed`) are already logged
by the jobs module as `job_status_changed`.
