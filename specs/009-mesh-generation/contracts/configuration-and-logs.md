# Contract: Configuration and logs (mesh generation)

**Feature**: [spec.md](../spec.md) | **Requirements**: REQ-ME-012, REQ-ME-022, REQ-ME-031,
REQ-ME-044, REQ-ME-066, REQ-ME-067

Add these to `Settings`, `.env.example`, and the living table in
`specs/001-backend-foundation/contracts/configuration-and-logs.md`.

## Environment variables

| Variable | Required | Default | Secret | Services | Meaning |
|----------|----------|---------|--------|----------|---------|
| `MESH_SECTOR_ANGLE_DEG` | no | `3` | no | api, worker | Sector angle when loads are along the axis within 1° (REQ-ME-013). Greater than 0 and at most 10. |
| `MESH_GENERATION_MAX_RUNTIME_SECONDS` | no | `1200` | no | api, worker | Job max runtime; ≤ `JOB_MAX_RUNTIME_LIMIT_SECONDS` |
| `MESH_GENERATION_MAX_WAIT_SECONDS` | no | `1800` | no | api, worker | Wall time from start until "did not finish" (REQ-ME-022); must be > runtime |
| `MESH_ELEMENT_LIMIT` | no | `3000` | no | api, worker | Refuse start if the sector estimate exceeds this element count, and fail the generation if the actual count exceeds it (REQ-ME-012) |
| `MESH_QUALITY_THRESHOLD` | no | `0.3` | no | api, worker | Count elements below this (REQ-ME-031) |
| `MESH_VIEW_SURFACE_ELEMENT_LIMIT` | no | `250000` | no | api, worker | Skip preview glTF above this (REQ-ME-044) |

Validators: angle in (0, 10]; wait > runtime; threshold in (0, 1]; limits ≥ 1.

## Log events (structlog)

Never log mesh coordinates, full BREP, or secrets.

| Event | Where | Level | Fields | REQ |
|-------|-------|-------|--------|-----|
| `mesh_generation_started` | api | info | `setup_id`, `account_id`, `job_id`, `kind` | REQ-ME-066 |
| `mesh_generation_succeeded` | worker | info | `setup_id`, `account_id`, `job_id`, `duration_ms`, `total_elements`, `total_nodes`, `kind` | REQ-ME-066 |
| `mesh_generation_failed` | worker; api or worker for a job that was lost or timed out | warning | `setup_id`, `account_id`, `job_id`, `reason` (`part_failed`, `internal`, `timeout`, `worker_lost`), `part_id?` | REQ-ME-066, REQ-ME-023 |
| `mesh_generation_refused` | api | info | `setup_id`, `account_id`, `reason` (`not_ready`, `already_generating`, `element_limit`, `not_revolution`, `sideways_load`, `axis_touch`, `analysis_not_ready`, `analysis_failed`, …) | REQ-ME-066 |
| `geometry_revolution_analysis_started` | worker | info | `geometry_id`, `job_id` | REQ-ME-016 |
| `geometry_revolution_analysis_failed` | worker | warning | `geometry_id`, `job_id`, `reason` | REQ-ME-016 |
| `mesh_deleted` | api | info | `setup_id`, `account_id` | REQ-ME-066 |
| `mesh_generation_discarded` | worker | info | `setup_id`, `account_id`, `job_id`, `reason` (`setup_deleted`, `geometry_replaced`, …) | REQ-ME-053, REQ-ME-054 |

The starting account is passed in the job params so the worker can name it on success,
failure and discard (REQ-ME-066, REQ-OW-053).
