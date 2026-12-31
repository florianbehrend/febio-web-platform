# Contract: Configuration and Log Events (additions of spec 003)

**Requirements**: REQ-SI-009, REQ-SI-013, REQ-SI-014, REQ-SI-017, REQ-SI-029, and the rules of spec 001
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
| `GEOMETRY_IMPORT_MAX_WAIT_SECONDS` | no | `600` | no | api, worker | Longest time from upload to a finished import, waiting in the queue included; after it the import is shown as failed (REQ-SI-029). Must be greater than `GEOMETRY_IMPORT_MAX_RUNTIME_SECONDS`. |

Frontend container (nginx):

| Variable | Default | Meaning |
|----------|---------|---------|
| `API_UPSTREAM` | `http://api:8000` | Where nginx forwards `/api/`. |
| `NGINX_MAX_BODY_SIZE` | `55m` | Largest request body nginx passes on to `/api/` (`client_max_body_size`). Keep it above `MAX_UPLOAD_BYTES` by the size of the multipart envelope. |

The upload limit lives in three places that change together: `MAX_UPLOAD_BYTES` (backend,
the authority), `NGINX_MAX_BODY_SIZE` (proxy) and the constant `MAX_UPLOAD_BYTES` in
`frontend/src/app/core/api/problem.ts` (text of the upload zone, check before sending,
message for a refusal by the proxy; a build-time value). With the defaults, files between
50 MB and 55 MB reach the backend, so the backend's
own limit produces the readable error; a larger file is refused by nginx without a Problem
body, and the frontend then shows its own sentence stating the limit (REQ-SI-013). The backend does not rely on nginx: it refuses a
request body above `MAX_UPLOAD_BYTES` + 1 MiB while it arrives (research R4).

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
| `geometry_upload_rejected` | api | warning | `setup_id`, `reason` (`unsupported_format`, `content_mismatch`, `too_large`, `body_too_large`, `empty`), `size_bytes` if known, `request_id` | REQ-SI-011 to REQ-SI-013 |
| `geometry_import_succeeded` | worker | info | `geometry_id`, `setup_id`, `body_count`, `duration_ms`, `job_id` | REQ-SI-015 |
| `geometry_import_failed` | worker | warning | `geometry_id`, `setup_id`, `reason` (`unreadable`, `no_solids`, `open_surfaces`, `internal`), `job_id` | REQ-SI-016, REQ-SI-028 |
| `geometry_import_discarded` | worker | info | `geometry_id`, `setup_id`, `reason` (`setup_deleted`, `superseded`, `geometry_deleted`), `job_id` | REQ-SI-009 |
| `geometry_deleted` | api, worker | info | `geometry_id` | REQ-SI-004, REQ-SI-009, REQ-SI-018 |
| `geometry_orphans_removed` | worker | info | `count` | REQ-SI-009 |
| `setup_changed` | api | info | `setup_id`, `account_id` (the acting account, spec 006 REQ-OW-053), `change` (for example `created`, `renamed`, `duplicated`, `deleted`, `part_renamed`, `mesh_size_set`, `material_assigned`, `fixation_set`, `contact_created`), `part_id` or `contact_id` if any, `source_setup_id` for `duplicated` (then `setup_id` is the copy), `version` (the new version; for `deleted` the last one), `request_id` | REQ-SI-094, REQ-GR-051 |
| `material_changed` | api | info | `material_id`, `change` (`created`, `updated`, `deleted`, `copied`), `account_id` (the acting account, spec 006), `version` (as for `setup_changed`), `request_id` | REQ-SI-036, REQ-OW-053, REQ-GR-051 |

The original file name is user input: it is logged only in `geometry_upload_accepted`,
truncated to 100 characters, with control characters removed.

Job status changes of the import (`queued → running → succeeded/failed`) are already logged
by the jobs module as `job_status_changed`.
