# Research: Running a Simulation

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Date**: 2026-12-18

Each entry: decision, rationale, alternatives considered. Sources are specs 001, 003, 006,
008, 009, ADR-013, ADR-014, solver spike 2 (`spikes/042-mesher-idealisation/`) and the
sharp-corner study (#117).

## R1 Where the run feature lives

- **Decision**: A new feature module `febio_platform.simulation`, in a new layer between
  `app` and `simulation_setup`. It may use the public surfaces of `simulation_setup`,
  `geometry`, `jobs`, `solver_adapter` and `identity`.
- **Rationale**: Runs have their own lifecycle, tables, storage, job type and API, and they
  outlive changes to the setup (REQ-RN-030, REQ-RN-035). Putting them into `simulation_setup`
  would double that module's size and mix two lifecycles. A module above `simulation_setup`
  can read setups and meshes without `simulation_setup` knowing about runs, so no import
  cycle arises. `results` stays reserved for #46.
- **Alternatives**: Inside `simulation_setup` (like the mesh in spec 009): rejected for size
  and lifecycle. Inside `results`: rejected, results read runs, not the other way round.

## R2 Who writes the solver input

- **Decision**: The `simulation` module builds a solver-neutral **model description**
  (dataclasses in `solver_adapter.schemas`: nodes, elements, rigid bodies, materials in
  stored form, contacts, boundary conditions, steps, settings). The FEBio adapter turns it
  into the `.feb` file in `prepare()`. The material conversion of research R11 (spec 003)
  happens in the adapter, too.
- **Rationale**: Principle V says no module other than the solver adapter may depend on
  FEBio. Writing the `.feb` format, FEBio's material names and parameter meanings, and its
  contact keywords outside the adapter would be such a dependency, and swapping the solver
  would mean rewriting `simulation`. The model description is what ADR-014 calls "the
  generated model", independent of the file format.
- **Alternatives**: Write the `.feb` in `simulation` and hand the adapter a directory, as the
  current `prepare(model_dir, ...)` allows: rejected for Principle V. A generic XML template
  engine: rejected, it moves FEBio knowledge into templates outside the adapter.
- **Consequence**: The `SolverAdapter` protocol gains `write_model(model, model_dir)`. That
  is an amendment of spec 001's solver adapter contract (REQ-BF-054), recorded with spec
  008's own amendment (REQ-SR-076) and made in this feature's first pull request.
  `write_model` returns a `WrittenModel` with the names of the reaction force files
  (`{part_id: file name}`), which the attempt stores, so the output can be read again
  later without building the model again and FEBio's file naming stays in the adapter
  (spec 012 REQ-RS-009; added in pull request 158).

## R3 Section outlines and the interference search

- **Decision**: Two new public functions in `geometry`, implemented in
  `geometry/internal/cad_kernel.py` from the spike's `idealise.py`:
  `section_outlines(geometry_id, axis) -> dict[body_id, Outline]` (half-plane section of
  each solid as an (r, z) polyline, deflection 0.002 mm) and
  `radial_interference(geometry_id, body_a, body_b, axis) -> float | None` (smallest radial
  movement of `body_b` that removes the overlap, bisection to 0.001 mm, `None` when they do
  not overlap). The axial play to the flank uses the same search along the axis.
- **Rationale**: Only `cad_kernel.py` may import OCP (ADR-007). The spike measured this
  approach: 0.120 mm for both example models in about 5 s. The outlines come from the CAD
  shape, not from spec 009's mesh, because a rigid part's mesh is coarse (1.0 mm for the
  Seating) while its contact surface must follow the real profile.
- **Alternatives**: Outlines from the solid mesh of spec 009: rejected for accuracy. A 2D
  polygon library (for example Shapely) for the overlap search: rejected, a new dependency
  with an ADR for something the CAD kernel already does.

## R4 Checking before the start (sharp corners, overlap in full 3D)

- **Decision**: A **run check** computed by a short job (`simulation_check`, general worker):
  sector or full 3D, readiness warnings, reachable sharp corners (`reachable_corners` from
  the spike's `build_feb.py`, angle below 160° between profile segments, within reach of a
  deformable part during the movement), and for full 3D whether contact partners overlap.
  The result is stored per setup together with the fingerprint of the inputs it was computed
  from (R6). Starting a run requires a check for the current fingerprint and an explicit
  `confirmed: true` (REQ-RN-013, REQ-RN-027).
- **The corner rule (REQ-RN-013)**: a corner of the outline of a rigid part with a prescribed
  movement is *sharp* when the angle between its two profile segments, inside the part, is
  below 160°. It is *reachable* when it lies at least 0.02 mm inside the radial band of the
  seal stretched over its seat, and ahead of the seal within the travel plus the seal's axial
  size. The 0.02 mm margin keeps the result stable: the reference assembly's lead-in opens
  3 µm outside the band (spike 2), so without a margin a change of a few µm in the sections
  would warn on the reference and stop it from being validated; the second example model's
  corner lies 0.130 mm inside the band (#117). Only moving parts are checked: the seal slides
  over them, while a seat touches the seal from the start through the interference fit and
  is not passed over.
- **Rationale**: The check reads CAD geometry, which must never happen in a request (AGENTS:
  uploaded files are parsed only in jobs), but the user must see its warnings before the run
  starts (REQ-RN-021 to REQ-RN-023). Keeping it separate from the run keeps the run states of
  REQ-RN-031 as specified.
- **Alternatives**: A "checking" and "awaiting confirmation" state on the run: rejected,
  adds states the spec does not have. Computing it during mesh generation: rejected, spec
  009 is approved without it, and corners depend on the movement, which does not dirty a mesh.

## R5 Attempts and jobs

- **Decision**: One job per attempt, job type `simulation_attempt` on the solver queue (spec
  008, REQ-SR-025). The handler builds the model, runs it through the adapter and records the
  attempt's outcome in the `simulation` tables. How the job ends follows spec 008:
  - the solver ended with an error termination before the full travel: the handler records
    `ended_early` and returns normally, so the job succeeds (spec 008 leaves this to the
    feature);
  - the solver stalled: the adapter stops it (REQ-SR-034); the handler records
    `solver_stalled`, submits the retry if due, and then fails the job with the error code
    `solver_stalled` through the jobs module (REQ-SR-037);
  - `timeout`, `solver_killed` and `worker_lost` are set by the system; the handler may no
    longer run, so these outcomes are read from the job record (R7).
  When a retry is due (REQ-RN-040) the handler submits it before it returns or fails. The
  repeat after `worker_lost` (REQ-RN-048) is submitted by `recover_lost_attempts`, a task the
  scheduler (Celery beat, already running the job reconciler) calls every 60 seconds: it finds
  attempts whose job failed as `worker_lost`, that have no repeat yet, and submits one.
  Run states are derived from the attempts and their jobs (R7).
- **Rationale**: Handlers must not change job status (AGENTS). A solver that stops early is a
  result, not a crash, so the job succeeds and the attempt records "ended early". Time limit,
  worker death and cancellation are seen through the job record (spec 008 reconciler), so the
  run can be derived without the handler running.
- **Alternatives**: One job for both attempts: rejected, the retry would share the first
  attempt's time limit and a worker death between them would lose the retry. Submitting the
  repeat after `worker_lost` from the handler: impossible, the handler is gone. Deriving it
  when the run is read: rejected, a read must not submit jobs.

## R6 Snapshot, fingerprint and duplicates

- **Decision**: `simulation_setup` gets a public `snapshot_setup(setup_id) -> SetupSnapshot`
  (all inputs of REQ-RN-030, with material values resolved, not ids) and
  `copy_mesh(setup_id, dest) -> MeshInfo` (kind, sector angle, axis, part files, mesh
  fingerprint). The run stores the snapshot as `snapshot.json` and a SHA-256
  **run fingerprint** over the canonical JSON of snapshot, mesh fingerprint and settings. The
  start service refuses a duplicate of a waiting, running, retrying or finished run under the
  setup row lock (REQ-RN-024, REQ-RN-037); there is no unique index, because run states are
  derived and two earlier runs with the same fingerprint may both finish.
- **Rationale**: Material values, not ids, because a material can be edited after the run
  (spec 006). Comparing the current snapshot's fingerprint with the run's answers "changed
  since" (REQ-RN-033) without storing diffs.
- **Alternatives**: Versioning meshes in spec 009: rejected in the grilling session.

## R7 Run state

- **Decision**: Stored per run: `cancel_requested`, and per attempt the outcome
  (`normal`, `ended_early`, `prepare_failed`, or a code the system set, see data-model.md)
  with travel reached; "no step converged" is derived from the travel reached. The API state is
  derived: `waiting` (latest attempt's job queued), `running` (first attempt running),
  `retrying` (retry attempt queued or running), `finished`, `incomplete`, `failed`,
  `cancelled` (REQ-RN-031). A repeat after `worker_lost` keeps the state of the attempt it
  repeats (`running` or `retrying`). The attempt's reason is its job's error code where the
  system set one (`timeout`, `solver_killed`, `solver_stalled`, `worker_lost`), else
  `ended_early` or `prepare_failed`, shown in plain words (REQ-RN-047).
- **Rationale**: The same pattern as the geometry import (spec 003) and the mesh (spec 009):
  no state can drift from the job record.

## R8 Progress as travel

- **Decision**: The adapter's `progress()` reports simulation time (REQ-SR-012). Step 2 maps
  simulation time linearly to travel (the movement's load curve is linear in step 2), so
  travel reached = (t − t_step1_end) / step2_duration × total travel, clamped to 0 while in
  step 1. Where the setup has only forces, progress is the share of simulation time.
- **Rationale**: Spec REQ-RN-053; no new solver output needed.

## R9 Largest penetration

- **Decision**: The adapter writes the contact gap of the deformable parts' contact surfaces
  to its output (the spike's logged `contact gap`), and `collect_results()` returns the
  largest gap as `max_penetration_mm` in a new optional field of `SolverResult`. FEBio's
  sliding-elastic contact gap is positive where a surface penetrates its partner (checked
  with FEBio 4.13 in PR 2, `tests/fixtures/febio/contact/`; spike 2's `curve.py` read it the
  same way); the first version of this entry and REQ-RN-066 had the sign the wrong way round.
- **Rationale**: REQ-RN-063 and ADR-014 ask for it; reading it needs FEBio's output format,
  which only the adapter may know.

## R9a What the solver writes (REQ-RN-066)

- **Decision**: The model description carries output requests; the FEBio adapter maps them to
  FEBio's plot file (node displacement, element stress, contact gap, contact pressure) and
  log-file data (rigid body reaction force per rigid part, simulation time) for every
  converged step. The `simulation` module records, per step, the step number and the travel
  of each part with a prescribed movement from its load curve (R8), 0 during the first step;
  the metadata holds the simulation time at which the second step begins. All values are
  sector values; the metadata holds `force_scale = 360 / sector_angle_deg` (1 for full 3D)
  and the units (mm, N, MPa, s).
- **Rationale**: The results feature (#46) needs a stable, specified list; the spike's
  `curve.py` read exactly the rigid body force and the contact gap.

## R10 Default settings and the sharp-corner settings

- **Decision**: Defaults of ADR-014 as one frozen `RunSettings` value: static analysis, full
  Newton, displacement tolerance 0.001, energy tolerance 0.01, minimum residual 1e-6 N, time
  stepper with halving cutbacks, largest step 0.05 mm travel, sliding-elastic contact with
  penalty 500, single pass, rigid profiles divided into segments of at most 0.05 mm,
  friction ramp from 0.01, sector angle as meshed. The ramp runs from the start of the second
  step to half of the travel before the moving part touches the seal, at most 30 % and at
  least 2 % of that step (30 %, as in spike 2, where the travel before contact is not known). Sharp-corner settings (REQ-RN-041): corner
  radius 0.1 mm, segments at most 0.03 mm, penalty 100, two-pass contact. User-changed runs
  (REQ-RN-044) keep the sharp-corner values for everything except the three fields.
- **Rationale**: These are the measured values; ADR-014 and #117. Two-pass contact is part of
  the measured retry, so it stays in the retry but is not a user field.

## R11 Material check against analytical responses

- **Decision**: One integration test per material model (linear elastic, Neo-Hooke,
  Mooney-Rivlin, Yeoh): a single hex8 under uniaxial stretch to 10 %, solved by FEBio in the
  solver image, compared with the analytical nominal stress within 1 %. Marked
  `integration` and `solver`, run in the CI job of spec 008 (REQ-SR-060).
- **Rationale**: REQ-RN-002 asks to verify the parameter meanings (research R11 of spec 003
  flagged them as unverified), and the reference case alone would not catch a wrong Mooney-
  Rivlin mapping.

## R12 Time limits

- **Decision**: `SIMULATION_SECTOR_MAX_RUNTIME_SECONDS` (default 3600) and
  `SIMULATION_FULL3D_MAX_RUNTIME_SECONDS` (default 21600), both capped by the solver job
  type's ceiling of spec 008. Full 3D runs are behind `SIMULATION_FULL3D_ENABLED`, `false` by
  default (REQ-RN-016); the check job refuses a full 3D mesh while it is off, so the 6 h limit
  only matters on platforms that switch it on. Passed per attempt with `submit_job(..., max_runtime_seconds=)`.
- **Rationale**: REQ-RN-038, REQ-RN-059. One hour is ten times the slowest sector run of
  spike 2 on the 2-vCPU VM estimate.

## R13 What the frontend polls

- **Decision**: The run list of the open setup is polled every 2 s while a run of it is
  active, every 30 s otherwise, as the mesh state in spec 009. No push channel.
- **Rationale**: Spec 009 and the geometry import already poll; one pattern.

## R14 New dependencies

- **Decision**: None. XML is written with the standard library in the adapter.
- **Rationale**: No ADR needed (AGENTS rule 6).
