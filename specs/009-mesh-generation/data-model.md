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
| `kind` | text | yes | `sector` of the stored mesh (REQ-ME-014) |
| `sector_angle_deg` | double | yes | Configured sector angle of the stored mesh |
| `axis` | jsonb | yes | Unit vector + origin of the stored revolved mesh |
| `cut_plane_nodes` | jsonb | yes | Node ids on each of the two cut planes, per part (REQ-ME-013) |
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
| *(absent)* | No stored mesh and the failure was dismissed (REQ-ME-024) |

If a generation fails but a previous mesh remains, state stays `ready` or `out of date`
and `failure_detail` is shown as a note (REQ-ME-027).

Reading a setup computes the mesh and analysis state without locking or writing. Starting
a generation, deleting a mesh, dismissing a failure, reading `GET …/mesh`, or the worker
records a gone, failed, or timed-out `pending_job_id` as a readable failure and clears the
pending fields (REQ-ME-022, REQ-ME-027). A previous mesh stays stored. Listing setups
does not load mesh or analysis.

### input_fingerprint (REQ-ME-050)

JSON object of the **choice and sizes**, not of raw load vectors:

- `geometry_id`
- ordered part ids and each `max_mesh_size_mm`
- `sector_angle_deg` used
- `kind` (`sector`)
- the axis identity (`axis_name` and origin)
- `loads_along_axis` (true when every prescribed movement and force is along the axis
  within 1°)

Raw movement and force **directions are not stored**. REQ-ME-050 names whether the loads
are along the axis within 1°, not the directions themselves. When reading a setup, take
the axis from the stored revolution analysis and recompute `loads_along_axis` from the
current movements and forces, then compare the resulting fingerprint with the stored one.
Do not parse CAD on read. Retyping a force from `(0, 1, 0)` to `(0, 2, 0)` or
`(0.001, 1, 0)` leaves the choice unchanged, so the mesh stays current (REQ-ME-052).
A direction change that takes a load more than 1° off the axis sets `loads_along_axis`
to false and marks the mesh out of date. A later start is then refused (REQ-ME-013).

Material ids, friction, fixation flags, the **size** of a movement or force, and part
**names** are excluded (REQ-ME-052).

While a generation is running, compare against the **stored** fingerprint, not
`pending_fingerprint`. The worker meshes with the part sizes in `pending_fingerprint` and
does not check the loads again. `pending_fingerprint` is applied to the stored mesh only
when the run succeeds (REQ-ME-057).

## Geometry revolution analysis (REQ-ME-016)

Stored on the geometry after import take-over. The mesh start request reads these fields
and does not open CAD files. `process_geometry` does not write them.

Per solid:

| Field | Type | Null | Notes |
|-------|------|------|-------|
| `is_revolution` | boolean | yes | Null until analysis exists |
| `axis_name` | text | yes | `x`, `y` or `z` when recognised |
| `axis_origin` | jsonb | yes | Point on the axis |
| `section_area_mm2` | double | yes | Half-plane section area of that solid |
| `section_touches_axis` | boolean | yes | True if the section meets r = 0 |

Per geometry:

| Field | Type | Null | Notes |
|-------|------|------|-------|
| `analysis_job_id` | UUID | yes | The one active or last analysis job for this geometry |
| `analysis_failure_detail` | text | yes | Readable reason if analysis failed or the job died; cleared when a retry starts |

Computed when reading a setup (REQ-ME-016):

| `geometry_analysis.state` | When |
|---------------------------|------|
| `pending` | Analysis missing and no stored analysis-failure reason |
| `ready` | Analysis stored for every solid and no analysis-failure reason |
| `failed` | `analysis_failure_detail` is set |

Reading a setup, starting a mesh, or starting the worker first records a dead, failed, or
timed-out `analysis_job_id` as `failed` when analysis is still missing.

A geometry imported before these columns exist has null analysis. Job
`geometry_revolution_analysis`, registered by `simulation_setup`, fills them after
take-over. At most one analysis job is active per geometry. If that job is gone, failed,
or past its time limit while analysis is still missing, `analysis_failure_detail` is set
to a readable reason. Until analysis is stored, mesh start is refused as
analysis-not-ready. If analysis fails, the geometry stays ready, and mesh start shows
that reason and submits the analysis job again if none is active. An empty section cut
sets `analysis_failure_detail`. The setup response includes analysis state `pending`,
`ready`, or `failed`. Migration `0015` must store section area, axis contact, and
`analysis_job_id`, not only the axis.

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
