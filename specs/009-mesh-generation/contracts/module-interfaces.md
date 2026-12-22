# Contract: Module interfaces (mesh generation)

**Feature**: [spec.md](../spec.md) | **Plan**: [plan.md](../plan.md)

## Module map

```text
app → simulation_setup → geometry, jobs, identity, core
                      ↘ internal/mesher.py (netgen only here)
```

No other module imports `netgen` or `simulation_setup.internal`.

## Public additions on `simulation_setup`

| Symbol | Signature (sketch) | Notes |
|--------|-------------------|--------|
| `register_job_types` | existing; also registers `mesh_generation` and `geometry_revolution_analysis` | Called from app/worker. `geometry` does not import `jobs`. Same pattern as `geometry_import`. |
| `start_mesh_generation` | `(setup_id, *, actor) -> MeshView` | 202 path; ownership + ready + stored analysis + estimate. If analysis is null, submit `geometry_revolution_analysis` and refuse as analysis-not-ready. If `analysis_failure_detail` is set, show that reason and submit the same job again. No CAD parse. |
| `delete_mesh` | `(setup_id, *, actor) -> None` | |
| `dismiss_mesh_failure` | `(setup_id, *, actor) -> None` | |
| `get_mesh` | `(setup_id) -> MeshView \| None` | Embedded in setup detail preferred |
| `open_mesh_preview` | `(setup_id) -> Path` | glTF edges; 404 if unavailable |

`SetupDetail` gains optional `mesh: MeshView | null` (state, stats, failure note,
`preview_available`, `kind`, `sector_angle_deg`).

## Job type `mesh_generation`

| | |
|--|--|
| Params | `setup_id`, `pending_generation_id`, `account_id` (starting owner, REQ-ME-066), pending fingerprint |
| Handler | Load geometry BREPs → mesh each sector part into `mesh/{pending_generation_id}/` → validate, including the actual element count against `MESH_ELEMENT_LIMIT` → on success swap that folder and fingerprint to the stored mesh; on failure set `failure_detail` and leave the stored mesh and its folder unchanged. Revolution, axis-contact and sideways-load refusals happen at start from stored analysis, not in this job. |
| Max runtime | `settings.mesh_generation_max_runtime_seconds` |
| Failures | Raise after recording readable reason; jobs module marks job failed |

## Job type `geometry_revolution_analysis`

Registered by `simulation_setup`, like `geometry_import`. The handler calls a public
function of `geometry`; it does not import `geometry.internal`.

| | |
|--|--|
| Params | `geometry_id` |
| Handler | `geometry.analyse_revolution(geometry_id)` (name sketch): CAD surface check, 0° section, revolved volume; store analysis or `analysis_failure_detail`. |
| Failures | Store the readable analysis-failure reason on the geometry. Do not mark the geometry import as failed. An empty section cut is this failure. |

## `geometry` usage

Read-only for meshing: body ids, solid shapes/BREP paths already available from import,
and stored revolution analysis (REQ-ME-016). `process_geometry` calls the public analysis
function after the solids are stored, using 0.05 mm surface samples and the 1 %
revolved-volume check. If that analysis fails, import still succeeds and the failure
reason is stored. If analysis is null or failed, `simulation_setup` submits
`geometry_revolution_analysis`. Mesh start only reads the stored values. If BREP is not
yet a public export, add a narrow public helper (e.g. `export_body_brep(geometry_id,
body_id, dest: Path)`), `analyse_revolution`, plus a public read of the stored analysis —
no OCP leakage into `simulation_setup` except through those helpers. `geometry` still
imports no other feature module.

## Import-linter

- Forbidden: `netgen` / `netgen.*` except `febio_platform.simulation_setup.internal.mesher`
- Existing OCP rule unchanged
