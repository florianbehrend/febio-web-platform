# Data Model: Mesh Generation

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Date**: 2026-12-18

Owned by `simulation_setup`. At most one **current** mesh per setup (REQ-ME-010). The stored
mesh and a generation in progress are separate, the same way geometry import keeps
`geometry_id` and `pending_geometry_id`: the previous mesh stays current until the new
generation succeeds. Mesh binaries live under `STORAGE_DIR`; the database holds state,
statistics and input fingerprints.

```text
setup 1──0..1 setup_mesh 1──* setup_mesh_part
                │
                ├── generation_id  → files under mesh/{generation_id}/
                └── pending_job_id → jobs.job (mesh_generation), only while generating
```

## setup_mesh

One row per setup that has a stored mesh, a generation in progress, or an undismissed
failure.

| Field | Type | Null | Notes |
|-------|------|------|-------|
| `id` | UUID | no | PK |
| `setup_id` | UUID | no | UNIQUE FK → `setup.id` ON DELETE CASCADE |
| `generation_id` | UUID | yes | Id of the **stored** mesh; names the folder on disk. Null when no mesh is stored. |
| `kind` | text | yes | `sector` \| `half` \| `ring` of the stored mesh (REQ-ME-014) |
| `sector_angle_deg` | double | yes | Revolve angle of the stored mesh: configured sector angle, 180, or 360 |
| `axis` | jsonb | yes | Unit vector + origin of the stored revolved mesh |
| `generated_at` | timestamptz | yes | When the stored mesh was committed |
| `duration_ms` | integer | yes | Duration of the stored generation |
| `total_elements` | integer | yes | |
| `total_nodes` | integer | yes | |
| `input_fingerprint` | jsonb | yes | REQ-ME-050 inputs of the **stored** mesh (success snapshot). Null when no mesh is stored. |
| `pending_generation_id` | UUID | yes | Folder written by the run in progress; swapped into `generation_id` only on success |
| `pending_job_id` | UUID | yes | Job of the run in progress; cleared on success or failure |
| `pending_fingerprint` | jsonb | yes | REQ-ME-050 inputs recorded at start (REQ-ME-057). Not compared with current inputs until success. |
| `failure_detail` | text | yes | Readable reason; cleared on dismiss / new start |
| `failure_dismissed` | boolean | no | default false |
| `preview_available` | boolean | no | Of the **stored** mesh; false when over view limit (REQ-ME-044) |
| `created_at`, `updated_at` | timestamptz | no | |

A failed run never overwrites `input_fingerprint`, `generation_id` or the stored files.
`pending_*` fields are cleared; the previous mesh keeps its fingerprint, so a size change
that started the run still shows the old mesh as **out of date** (REQ-ME-010, REQ-ME-027,
REQ-ME-057).

### API-facing mesh state (REQ-ME-*)

Computed when reading a setup (same idea as geometry import state):

| State | When |
|-------|------|
| *(absent)* | No `setup_mesh` row |
| `generating` | `pending_job_id` queued/running and within wait limit |
| `ready` | Stored mesh exists and stored fingerprint matches current inputs |
| `out of date` | Stored mesh exists and stored fingerprint ≠ current inputs (REQ-ME-051) |
| `failed` | No stored mesh and undismissed failure |

If a generation fails but a previous mesh remains, state stays `ready` or `out of date`
and `failure_detail` is shown as a note (REQ-ME-027).

### input_fingerprint (REQ-ME-050)

JSON object of the **choice and sizes**, not of raw load vectors:

- `geometry_id`
- ordered part ids and each `max_mesh_size_mm`
- `sector_angle_deg` used
- `kind` (`sector` / `half` / `ring`)
- the axis identity (`axis_name` and origin)

Raw movement and force **directions are not stored**. REQ-ME-050 names the revolve kind
as the input, not the directions themselves. When reading a setup, recompute that
choice (and axis) from the current geometry, movements and forces, then compare the
resulting fingerprint with the stored one. Retyping a force from `(0, 1, 0)` to `(0, 2, 0)`
or `(0, 0.9999, 0)` leaves the choice unchanged, so the mesh stays current (REQ-ME-052).
A direction change that **does** flip sector ↔ half/ring changes `kind` and marks the mesh
out of date. A setup that is no longer a body of revolution cannot start a new generation
(REQ-ME-013); an existing mesh then becomes out of date.

Material ids, friction, fixation flags, the **size** of a movement or force, and part
**names** are excluded (REQ-ME-052).

While a generation is running, compare against the **stored** fingerprint, not
`pending_fingerprint`. `pending_fingerprint` is applied to the stored mesh only when the
run succeeds (REQ-ME-057).

## setup_mesh_part

Rows belong to the **stored** generation. Parts of a run in progress are written only
under that run's folder until success; then they replace the stored part rows.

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
| `storage_key` | text | no | Path under that generation's folder |

Unique (`setup_mesh_id`, `setup_part_id`).

## Files on disk

Each generation writes its own folder. The current mesh is the folder named by
`generation_id`. A run that fails or is discarded leaves the previous folder untouched
and deletes `mesh/{pending_generation_id}/`.

```text
{STORAGE_DIR}/setups/{setup_id}/mesh/{generation_id}/
  mesh.json          # optional index
  preview.glb        # surface edges (if preview_available)
  parts/{part_id}.meshbin   # nodes + elements (internal format)
```

Fixed paths such as `mesh/parts/{part_id}.meshbin` are not used: a half-finished run must
not mix old and new part files.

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
locks the setup before committing success; if geometry was replaced or the setup is gone,
discard the pending folder and do not change the stored mesh (mirror geometry import).

## Ownership

Start, delete, dismiss: owner only (REQ-ME-060). Read mesh state/stats/preview: any
signed-in user. New write operations must be listed in `backend/tests/ownership_requests.py`
(REQ-ME-061 / REQ-OW-061).
