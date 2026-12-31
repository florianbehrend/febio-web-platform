# Contract: Module interfaces (running a simulation)

**Feature**: [spec.md](../spec.md) | **Plan**: [plan.md](../plan.md)

## Module map

```text
app → simulation → simulation_setup → geometry, materials, jobs
          │      ↘ geometry (section outlines, interference)
          │      ↘ jobs (simulation_check, simulation_attempt)
          └──────→ solver_adapter (model description → solver)
```

`simulation` is a new feature module (research R1). Import-linter changes in
`backend/pyproject.toml`:

- Layers contract: `app` → `results` → `simulation` → `simulation_setup : projects` →
  `jobs : solver_adapter : geometry : materials` → `identity` → `core`. `results` moves out
  of the layer of `simulation_setup` and above `simulation`, so the results feature (#46) can
  read runs (research R1, REQ-RN-060).
- New forbidden contract: `febio_platform.simulation.internal is private to simulation`.
- `tests/architecture/test_module_layout.py`: add `simulation` to `MODULES`.
- AGENTS.md "Module rules": `simulation` may use `simulation_setup`, `geometry`, `jobs` and
  `solver_adapter` (public surface only).

## Public additions on `simulation_setup`

| Symbol | Signature (sketch) | Notes |
|--------|-------------------|-------|
| `snapshot_setup` | `(setup_id) -> SetupSnapshot` | Parts, resolved material values (not ids), fixations, movements, forces, contacts, mesh sizes, geometry id, held-stiff flags |
| `copy_mesh` | `(setup_id, dest: Path) -> MeshInfo` | Copies spec 009's mesh files; `MeshInfo` = kind, sector angle, axis, per-part file and element types, cut-plane nodes, mesh fingerprint. Raises `MeshNotReady` with the mesh state |
| `snapshot_and_copy_mesh` | `(setup_id, dest: Path) -> (SetupSnapshot, MeshInfo)` | Both under one setup lock, so they belong together (research R6) |
| `load_mesh_part` | `(path) -> MeshPart` | Reads one copied part mesh (nodes, elements); the file format stays internal to `simulation_setup` (spec 009 data-model.md, "Files on disk") |
| `lock_setup_for_change` | existing (spec 006) | Used before starting, cancelling, deleting runs |
| `evaluate_readiness` | existing | Warnings for the check |

`SetupSnapshot` and `MeshInfo` live in `simulation_setup/schemas.py` and are frozen
Pydantic models, so their canonical JSON is the fingerprint input.

## Public additions on `geometry`

| Symbol | Signature (sketch) | Notes |
|--------|-------------------|-------|
| `section_outlines` | `(geometry_id, axis: Axis) -> dict[UUID, Outline]` | Half-plane section per body (by body id) as a closed, clockwise (r, z) polyline with area and centroid; OCP only in `cad_kernel.py` (research R3) |
| `radial_interference` | `(geometry_id, body_a, body_b, axis) -> float \| None` | Smallest radial move of `body_b` that clears `body_a`, bisection to 0.001 mm; positive towards the axis, negative away from it; `None` without overlap |
| `axial_play` | `(geometry_id, body_a, body_b, axis, direction, *, radial_offset_mm=0.0) -> float \| None` | How far `body_a`, first moved radially by `radial_offset_mm`, moves along the axis before it touches `body_b`; `None` beyond 10 mm. Used for the play to the flank and for a moving part's approach |
| `Axis`, `Outline` (`schemas.py`) | frozen models | Axis: global axis through an origin, with radial and tangential directions of the section half-plane |

## Public additions on `solver_adapter`

| Symbol | Notes |
|--------|-------|
| `ModelDescription` (in `schemas.py`) | Solver-neutral: parts with nodes/elements or rigid outlines, materials in stored form (spec 003), contacts, symmetry planes, fixations, movements with load curves, steps, `RunSettings`, output requests of REQ-RN-066 (research R9a) |
| `SolverAdapter.write_model(model, model_dir) -> WrittenModel` | New protocol method; FEBio writes the `.feb` and converts materials (research R2, R11). `WrittenModel.reaction_files` is `{part_id: file name}` of the reaction force file of each part in `OutputRequests.rigid_reaction_forces`, the name the solver actually writes (REQ-RN-066) |
| `SolverResult.max_penetration_mm: float \| None` | Research R9 |
| `SolverResult.time_steps: int \| None` | Converged time steps from the solver log (REQ-RN-062) |
| `SolverProgress.sim_time` | Existing (spec 008); mapped to travel in `simulation` (research R8) |

Amends spec 001's solver adapter contract (REQ-BF-054); the amendment lands with the first
pull request of this feature.

## Public surface of `simulation`

| Symbol | Notes |
|--------|-------|
| `build_model(snapshot, mesh_info, mesh_parts, measurements, settings) -> BuiltModel` | Pure: the `ModelDescription` plus marks, automatic changes, sharp corners, force scale, start of step 2, total travel, interferences and model size (#103) |
| `measure_geometry(snapshot, mesh_info) -> GeometryMeasurements` | Outlines, interferences, axial plays and approaches from `geometry`; job handlers only (#103) |
| `assign_roles`, `ModelRefused` | Roles of ADR-014 (rigid, deformable, seats, moving parts, contacts); `ModelRefused.code` such as `no_deformable_part`, `overlap_full3d`, `movement_across_axis`, `force_across_axis`, `force_without_effect` (#103, #163) |
| `RunSettings`, `SettingsOrigin`, `DEFAULT_SETTINGS`, `SHARP_CORNER_SETTINGS`, `user_settings` | Research R10, REQ-RN-041, REQ-RN-044 (#103) |
| `register_job_types()` | `simulation_check` (general queue), `simulation_attempt` (solver queue, REQ-SR-025) |
| `router` | Added with `identity.include_protected` |
| `remove_orphan_run_files()` | Periodic clean-up, like `geometry.remove_orphan_files` |
| `recover_lost_attempts()` | Called by the scheduler every 60 s (composition root): submits one repeat for each attempt whose job failed as `worker_lost` (REQ-RN-048, research R5) |

Setup deletion: the database cascade removes the run rows; files go through
`remove_orphan_run_files`. An attempt handler checks every 5 s whether its run still exists
and is not cancelled; otherwise it stops the solver with the adapter's stop operation
(REQ-SR-076) and returns
(REQ-RN-034, REQ-RN-035). `simulation_setup` never imports `simulation`.

## Job types

| Job type | Queue | Params | Handler | Max runtime |
|----------|-------|--------|---------|-------------|
| `simulation_check` | general | `setup_id`, `snapshot_fingerprint` | Snapshot → outlines → corners / overlaps → store result | 120 s |
| `simulation_attempt` | solver | `run_id`, `attempt` | Build `ModelDescription` → `write_model` → `prepare` → `run` → poll `progress` (records travel every 5 s) → `collect_results` → record outcome and file size → submit retry if due → on a stall, fail with `solver_stalled` (REQ-SR-037); on any other error, collect what the solver wrote, record `platform_error` and raise again (REQ-RN-039) | per run (research R12), the solver gets it less the time used and 60 s (REQ-RN-038); default stall timeout |

## Ownership guard

Every write route (start, cancel, delete, rerun, check) is added to
`backend/tests/ownership_requests.py` (REQ-RN-051, REQ-OW-061).
