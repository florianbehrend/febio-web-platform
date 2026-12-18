# Data Model: Mesh Generation

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Date**: 2026-12-18

Owned by `simulation_setup`. At most one current mesh per setup (REQ-ME-010). Mesh binaries
live under `STORAGE_DIR`; the database holds state, statistics and input fingerprints.

```text
setup 1──0..1 setup_mesh 1──* setup_mesh_part
                │
                └── job_id → jobs.job (mesh_generation)
```

## setup_mesh

| Field | Type | Null | Notes |
|-------|------|------|-------|
| `id` | UUID | no | PK |
| `setup_id` | UUID | no | UNIQUE FK → `setup.id` ON DELETE CASCADE |
| `state` | text | no | Derived for API; stored hints below |
| `job_id` | UUID | yes | Active or last generation job |
| `kind` | text | yes | `sector` \| `full3d` when ready (REQ-ME-014) |
| `sector_angle_deg` | double | yes | Set when `kind = sector` |
| `axis` | jsonb | yes | Unit vector + origin when sector |
| `generated_at` | timestamptz | yes | |
| `duration_ms` | integer | yes | |
| `total_elements` | integer | yes | |
| `total_nodes` | integer | yes | |
| `input_fingerprint` | jsonb | no | Snapshot of REQ-ME-050 inputs at start |
| `failure_detail` | text | yes | Readable reason; cleared on dismiss / new start |
| `failure_dismissed` | boolean | no | default false |
| `preview_available` | boolean | no | false when over view limit (REQ-ME-044) |
| `created_at`, `updated_at` | timestamptz | no | |

### API-facing mesh state (REQ-ME-*)

Computed when reading a setup (same idea as geometry import state):

| State | When |
|-------|------|
| *(absent)* | No `setup_mesh` row |
| `generating` | Job queued/running and within wait limit |
| `ready` | Mesh stored and fingerprint matches current inputs |
| `out of date` | Mesh stored and fingerprint ≠ current inputs (REQ-ME-051) |
| `failed` | No stored mesh (or cleared) and undismissed failure |

If a generation fails but a previous mesh file remains, state stays `ready` or `out of date`
and `failure_detail` is shown as a note (REQ-ME-027).

### input_fingerprint (REQ-ME-050)

JSON object including: `geometry_id`, ordered part ids, each `max_mesh_size_mm`,
`sector_angle_deg` setting used, `kind` chosen (`sector` / `full3d`), and for sector the
axis identity. Directions of movements/forces that affect kind are included so a change that
flips sector↔full3d dirties the mesh (REQ-ME-050). Material ids, friction, fixation flags
and part **names** are excluded (REQ-ME-052).

## setup_mesh_part

| Field | Type | Null | Notes |
|-------|------|------|-------|
| `id` | UUID | no | PK |
| `setup_mesh_id` | UUID | no | FK CASCADE |
| `setup_part_id` | UUID | no | Part at generation time |
| `max_mesh_size_mm` | double | no | Size used |
| `element_count` | integer | no | |
| `node_count` | integer | no | |
| `element_types` | jsonb | no | e.g. `{"hex8": 252}` |
| `quality_min` | double | no | 0..1 |
| `quality_mean` | double | no | 0..1 |
| `quality_below_threshold` | integer | no | |
| `storage_key` | text | no | Relative path under setup mesh folder |

Unique (`setup_mesh_id`, `setup_part_id`).

## Files on disk

```text
{STORAGE_DIR}/setups/{setup_id}/mesh/
  mesh.json          # optional index
  preview.glb        # surface edges (if preview_available)
  parts/{part_id}.meshbin   # nodes + elements (internal format)
```

Exact binary format is an implementation detail; must support volume checks (REQ-ME-007),
edge-length checks (REQ-ME-005) and edge extraction for preview (R11).

## State transitions

```text
(none) --start--> generating --success--> ready
                      |--fail, no prior mesh--> failed
                      |--fail, prior mesh--> ready|out_of_date + failure note
ready --input change--> out_of_date
ready|out_of_date --delete--> (none)
* --new geometry ready--> (none)  (REQ-ME-053)
* --setup deleted--> files and rows gone (REQ-ME-054)
```

Starting generation while `generating` → 409 (REQ-ME-004). Delete/dismiss while
`generating` → 409 (REQ-ME-025).

## Concurrency

Every write that touches mesh or setup mesh inputs uses `lock_setup_for_change` (spec 006)
then updates mesh rows in the same transaction (REQ-ME-058 / REQ-SI-096). The job handler
locks the setup before committing success; if `pending` geometry changed or setup is gone,
discard results (mirror geometry import).

## Ownership

Start, delete, dismiss: owner only (REQ-ME-060). Read mesh state/stats/preview: any
signed-in user. New write operations must be listed in `backend/tests/ownership_requests.py`
(REQ-ME-061 / REQ-OW-061).
