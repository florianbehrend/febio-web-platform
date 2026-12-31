# Research: Viewing Results

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Date**: 2026-12-30

Each entry: decision, rationale, alternatives considered. Sources are specs 001, 003, 006,
008, 009 and 010, ADR-006, ADR-008, ADR-014, the run tables of pull request 158 (migration
0017) and its FEBio fixture `backend/tests/fixtures/febio/contact/` (FEBio 4.13.0).

## R1 Where the feature lives

- **Decision**: The reserved module `febio_platform.results`. It is already in its own layer
  above `simulation` (`backend/pyproject.toml`, spec 010 module-interfaces). It uses the
  public surfaces of `simulation` (runs, their output and their lock), `simulation_setup`
  (setup names, `SetupSnapshot`), `solver_adapter` (reading the output), `jobs` and
  `identity`. No module imports `results`, except `app`.
- **Rationale**: Results read runs; runs do not know about results (spec 010 research R1).
  The layer is in place, so only the forbidden contract for `results.internal`, which
  exists already, and AGENTS.md's module rules need an update.
- **Alternatives**: Inside `simulation`: rejected, the reading rules, exports and comparison
  would double that module and mix two lifecycles (a result is read again; a run is not).

## R2 What the solver adapter reads, and what it returns

- **Decision**: A new operation on the `SolverAdapter` protocol,
  `read_step_values(output_dir, reaction_files, *, max_bytes) -> StepValues`, that reads FEBio's
  log and its `rigid_body_data` files and returns, for every converged step, the simulation
  time and, for each rigid part in `reaction_files`, the reaction force (x, y, z) by part id.
  `reaction_files` is the map `{part_id: file name}` that `write_model` returned for the
  attempt (R3); callers pass it on and never build or interpret a file name. It is a pure file
  reading: no process, no solver. It raises `OutputUnreadable(code, detail)` with the codes
  `output_missing`, `output_truncated`, `output_malformed` and `step_values_too_large`. The
  results module never opens a solver file itself (REQ-RS-011).
- **Format, as FEBio 4.13 writes it** (fixture `rigid_Plate.txt`): blocks of `*Step  = n`,
  `*Time  = t`, `*Data  = Fx;Fy;Fz` and one line `id,Fx,Fy,Fz` per converged step, starting
  with step 0 at time 0. The reader requires: increasing times; the same times in every
  rigid file; exactly three finite numbers per line; and, where the log says that the run
  ended normally, a last time equal to the end time of the log. A block cut off in the middle
  is `output_truncated`; anything else that does not match is `output_malformed`
  (REQ-RS-005, REQ-RS-007).
- **Rationale**: The writer already asks FEBio for exactly these files (spec 010 research
  R9a, `writer.py`: `rigid_<name>.txt` with `Fx;Fy;Fz`). The step values are tiny (one line per
  rigid part and step, a few kB for the reference case), so they are read whole once the
  size check has passed.
- **Alternatives**: Reading the binary plot file (`.xplt`) for the forces too: rejected, it
  needs a binary parser that only the 3D view needs (R12), and it would tie the curve to the
  large file. Reading in `collect_results` during the attempt: rejected, a result must be
  readable again later with new rules (REQ-RS-006, REQ-RS-009), from the kept files.

## R3 Travel, and the point at travel 0

- **Decision**: The travel is not read from FEBio; it follows from the simulation time, as in
  spec 010 research R8: in step 2 the movement's load curve rises linearly from 0 to 1 over
  one unit of time, so `travel = clamp(t − t₂, 0, 1) × total travel`, where `t₂` is the
  simulation time at which step 2 begins (REQ-RN-066) and the total travel is the length of
  the part's movement vector in the snapshot. `BuiltModel.travel_at` already computes this.
  A step belongs to step 2 when `t > t₂ + ε`, with `ε = 1e-9 × max(1, t₂)`. The point at
  travel 0 is the last converged step with `t ≤ t₂ + ε` (REQ-RS-003); every later step is a
  point of the curve. A run whose output has no step with `t > t₂ + ε` has no result
  (REQ-RS-055).
- **Rationale**: The travel is what the user entered, so a finished curve ends exactly at
  the total travel (spec session 2026-12-29). A position read from FEBio would differ by
  rounding only. Spec 010's metadata holds `t₂` (REQ-RN-066).
- **Dependency**: reading an output again later needs `t₂` and which output file holds the
  reaction force of which rigid part. Pull request 158 has both since 2026-12-31:
  migration 0017 adds the columns `step2_start_time` and `reaction_files` to the attempt
  ([contracts/module-interfaces.md](contracts/module-interfaces.md)), and `write_model` returns
  the file names. The attempt handler of spec 010 (its T041) fills the columns. PR 1 of this
  feature cannot be merged before both are on `main`.
- **File names**: `SolverAdapter.write_model` returns a `WrittenModel` whose `reaction_files`
  is `{part_id: file name}` for the parts whose
  reaction force the model asks for, for example `rigid_O_Ring_2.txt`, and the attempt stores
  that map as `reaction_files`. The writer replaces characters FEBio does not accept and
  numbers names that then clash ("O-Ring", "O Ring"), so a part's name does not give its file.
  Full file names, not stems, keep the `rigid_….txt` pattern inside the adapter (Principle V).
- **Alternatives**: Reading the rigid body's position (`x;y;z`) from FEBio as the travel:
  rejected for the reason above, and it would add a second file per part. Recomputing `t₂`
  and the file names from the snapshot by building the model again: rejected, it would make old
  runs depend on today's model builder. Storing the model names of the rigid parts and deriving
  the files from them: rejected, the number of a clashing name also depends on the deformable
  parts and on the order of writing, which `jsonb` does not keep, and a later change of the
  naming rule would break reading old outputs (REQ-RS-009).

## R4 The mounting force and its sign

- **Decision**: For a driven part with movement direction `d` (unit vector of the snapshot's
  movement) and reaction force `F` from R2:
  - full 3D: `force = F · d` (REQ-RS-023), not scaled;
  - sector: `force = (F · a) × sign(d · a) × force_scale`, where `a` is the axis of the
    run's mesh copy (`MeshInfo.axis`) and `force_scale` the attempt's value
    (REQ-RS-021). `d · a` is at least cos 1° (REQ-ME-013), so the sign is never 0.

  The sign of FEBio's `rigid_body_data` force is the sign of the force the prescription
  applies to the body: in the fixture the plate is pushed down (−y) into the block in step 1
  and `Fy` is negative, so `F · d` is positive when the part has to be pushed, as REQ-RS-021
  defines. A unit test on the fixture fixes this sign, so a change of FEBio's convention fails
  CI.
- **Rationale**: One multiplication with the stored factor, exactly once (REQ-RS-021,
  REQ-RS-110). The cross-axis components cancel over the ring and are dropped.
- **Alternatives**: Scaling `F · d` for a sector: rejected by the spec (session 2026-12-29),
  it would scale components that cancel.

## R5 Key values

- **Decision**: One pure function `key_values(points, complete)`: for a complete curve the
  peak is the largest force, at the smallest travel where it occurs; `rising_at_end` when that
  is the last point; the force at the end is the last point. For an incomplete curve:
  highest force reached, its travel, travel reached and total travel, and no peak and no end
  force (REQ-RS-030 to REQ-RS-032). Curve complete means the run is `finished` (REQ-RN-031).
  Equal forces are compared as floats, without tolerance: the values are the stored ones.
- **Rationale**: Fixed, repeatable rules (REQ-RS-006). Every value in the API is the stored
  float (REQ-RS-033); the screens round to two decimals.

## R6 When a result is read

- **Decision**: Three triggers, one reading job type `result_read` on the general queue
  (not the solver queue), max runtime 300 s:
  1. **Run ended.** `simulation` calls the callbacks registered with
     `simulation.on_run_final(callback)` after the commit that makes a run final with no
     retry or repeat pending (REQ-RS-001). `results` registers one at start-up
     (`results.register()`, composition root). The callback submits the job.
  2. **Sweep.** `results.read_missing()` runs every 60 s. It asks
     `simulation.final_runs(ended_after=now − 24 h)` and starts a reading for every run that is
     eligible and has no result row, and it checks the readings in progress (R7). A second
     periodic call, once a day at a fixed time of day, is `read_missing(all_runs=True)`: it asks
     `final_runs(ended_after=None)`, with no time window, so a run whose callback was lost
     while the scheduler was down for longer than 24 h is still found. The 24 h window only
     limits the cost of the frequent pass. The two calls are two entries of the schedule, so
     nothing has to remember when the last daily pass ran.
  3. **Read again** (REQ-RS-009), from the API. It starts a reading also for an eligible run
     that has no row yet: the insert under `lock_run` with `ON CONFLICT DO NOTHING` cannot
     start a second reading, so a user can recover such a run at once.

  Eligible means: final, not cancelled, and some step of step 2 converged (from the attempt's
  `travel_reached_mm > 0` or `sim_time_reached > t₂`); the reading confirms it from the files.
- **Periodic calls need an ADR of their own.** The only periodic task today is `jobs.reconcile`,
  in `beat_schedule` in `jobs/internal/celery_app.py`. AGENTS.md allows a change of the Celery
  settings only with an ADR, and `jobs` may not import `results`. Spec 010 needs the same for
  `recover_lost_attempts` (its T058). One ADR decides how a module above `jobs` registers a
  periodic call; it is a pull request of its own and must be accepted before T021.
- **Runs older than the feature**: the migration inserts a row `before_feature` for every run
  that is final when it runs. The sweep never reads such a row; only "Read again" does
  (REQ-RS-009). Runs still active at migration time are read when they end.
- **Rationale**: SC-003 asks for 30 s after the end of a run; the callback gives seconds, the
  sweep a bounded fallback. The pattern matches `recover_lost_attempts` of spec 010 (R5) and
  the scheduler that exists.
- **Alternatives**: Submitting the job from `simulation` in the run's transaction: rejected,
  `simulation` cannot import `results` (layer). A database trigger: rejected, logic outside
  the code and the tests.

## R7 Result state, reading twice, and deletion

- **Decision**: One row per run in `run_result` (data-model). The state the API reports is
  derived (REQ-RS-002) from the run and the row:

  | Run / row (the first line that matches) | API state |
  |-----------|-----------|
  | Run not final, or retry pending | `no_result`, reason `not_ended` |
  | Run cancelled | `no_result`, reason `cancelled` |
  | Final, no step of step 2 converged according to the metadata, or row `no_result` | `no_result`, reason `no_converged_step` |
  | No row yet (eligible) | `being_read` |
  | Row `available` | `available` (with `reading_again` while a token is set, and the last failure if any) |
  | Any other row with a token set (`reading`, `not_available`, `before_feature`) | `being_read` |
  | Row `before_feature` | `no_result`, reason `before_feature` |
  | Row `not_available` | `not_available` with reason |

- **No step after `t₂` in the files**: where the metadata makes a run eligible but the files
  have no converged step with `t > t₂ + ε`, the reading stores the row `no_result` with
  `no_converged_step`. The API state is the same as where the metadata already say so, and
  "Read again" is refused with 409 (REQ-RS-055). It is not a failed reading.
- **One reading at a time**: `start_reading` works in one transaction under the setup row lock
  that changes of a setup's runs take (`simulation.lock_run`). It does nothing if a token is
  set (REQ-RS-009, edge case "asked twice"). Otherwise it
  1. makes a new UUID, the `reading_token`,
  2. submits the job with that token in its params, and
  3. inserts or updates the row with `reading_token` and `reading_job_id`, the id that
     `submit_job` returned, and commits.

  The token is not the job's id: `submit_job` makes that id itself, and a handler gets only its
  params. The mesh generation works the same way (`pending_generation_id` and `job_id`, spec
  009). The job reads the files without a lock, then takes the lock, which also waits for step
  3, checks that the run still exists and that the row's token is the one in its params, and
  only then stores the result and clears token and job id (REQ-RS-010). A job that finds the
  run gone or another token stores nothing. The callback and the sweep at once give one
  reading, because the second one finds the token.
- **A submission that fails**: `submit_job` raises `QueueUnavailable` (REQ-BF-037) and the
  transaction is rolled back, so the row is as it was before, or does not exist. No row can
  stay `reading` without a job (check constraint in data-model). The next sweep starts a run
  without a row again; "Read again" answers 503, as other operations do when the queue is
  down. After a crash between submission and commit, the job finds no matching token and
  stores nothing, and the sweep starts again.
- **A job that dies**: every call of `read_missing()` selects **every `run_result` row with
  `reading_token IS NOT NULL`**, whatever the run's age, and looks up `reading_job_id` with
  `jobs.get_job`. Under `lock_run` it clears the token where the job
  - is final without having stored,
  - is unknown to `jobs` (`JobNotFound`), or
  - is still queued more than `RESULTS_READING_MAX_WAIT_SECONDS` (default 1800 s) after its
    `created_at`: a lost broker message must not keep a reading open forever.

  A running job is never cleared here: `jobs.reconcile` makes it final when its worker is gone
  or it exceeds its max runtime of 300 s. Time in the queue, which geometry imports and
  meshing share, therefore does not count as reading time (as for the geometry analysis of
  spec 009). The failure is recorded as `reading_lost`: a row without an earlier result becomes
  `not_available`; an `available` row keeps its curves and gets `failed_*` (REQ-RS-009). So the
  state cannot stay `being_read` or `reading_again` for good.
- **Deletion**: `run_result.run_id` references `simulation_run.id` with `ON DELETE CASCADE`
  (REQ-RS-010); no file of its own exists until the 3D view (R12).
- **Alternatives**: A state column on `simulation_run`: rejected, it is `simulation`'s table.

## R8 How the curves are stored

- **Decision**: In `run_result.curves`, `jsonb`: one object per driven part with its points as
  pairs `[travel_mm, force_n]` of floats. Python writes floats with the shortest repr that
  reads back to the same value, and PostgreSQL's `jsonb` keeps numbers as exact decimals, so
  the value read back is the stored float (REQ-RS-033, REQ-RS-110). The key values are stored
  with the curve, computed once by R5.
- **Rationale**: A curve has some hundred points (the reference case: about 80 steps in step
  2, REQ-RN-010); the whole result is a few kB and is served from one row (SC-002).
- **Alternatives**: A points table: rejected, no query needs single points. `double
  precision[]`: equally exact, but `jsonb` keeps the curve and its metadata together.

## R9 Comparison

- **Decision**: Not stored (Key Entities). `GET /api/v1/comparisons?runs=<runId>[:<partId>],…`
  ([contracts/rest-api.md](contracts/rest-api.md)). The order of the address is the order of
  the comparison; the first run that has a curve is the reference (REQ-RS-063, REQ-RS-067).
  Making another run the reference is a new address with that run first, so the address alone
  describes what is shown (REQ-RS-066). The server computes the key-value table, the
  differences and the input differences, so that every client gets the same numbers.
- **Input differences**: a pure function over the runs' snapshots and metadata. Where all
  snapshots have the same `geometry_id`, parts pair by `body_id` and contacts by their pair of
  paired parts (REQ-RS-065); a part or contact without a partner in every run is named as
  "only in run …". Otherwise the comparison says that the geometry differs and compares only
  the model (kind, sector angle) and the run settings. Values compared: material name and
  values, fixation, movement, force, friction, mesh size, model, settings.
- **Differences of key values** (REQ-RS-063, REQ-RS-064): for each run against the
  reference, only where both are finished; forces in N and, where the reference force is
  positive, in percent; travel in mm.
- **Access**: each run is checked with `simulation.get_run(run_id, viewer)`. A run that does
  not exist and one the viewer may not see give the same entry `{"state": "gone"}`
  (REQ-RS-067). More than four distinct runs give 400 with a reason that names no run; a run
  named twice counts once (REQ-RS-061).
- **Choosing runs** (REQ-RS-068): the run list of each setup gets "Add to comparison"; the
  chosen runs are kept in the browser (local storage) and shown as a bar with "Compare"; no
  server state.

## R10 Exports

- **Decision**: CSV, written by the backend with Python's `csv` module (RFC 4180, UTF-8 with
  BOM so spreadsheets read umlauts, comma separator, full stop as decimal sign). First the
  metadata as `name,value` rows (setup, run, start time, driven part, model with the
  statement of REQ-RS-021, key values, marks, rules version), then one empty row, then the
  table with the columns `Travel (mm)` and `Mounting force (N)`; the comparison file adds a
  first column `Run` (REQ-RS-070, REQ-RS-071). Numbers are written with `repr(float)`, which
  reads back to the same value (SC-008).
- **Text cells** (REQ-RS-073): every cell that holds user text and starts with `=`, `+`, `-`,
  `@`, a tab or a carriage return gets a leading `'`; numbers are written by the system and
  are never escaped. The response has `Content-Disposition: attachment` and
  `X-Content-Type-Options: nosniff`.
- **Report** (P3, REQ-RS-072): one HTML page rendered by the backend with the standard
  library (`string.Template` and `html.escape` for every value), with the chart as inline SVG
  drawn by the same rules as the screen (R11), its own inline styles, no script and no
  external reference, and a `Content-Security-Policy: default-src 'none'; style-src
  'unsafe-inline'` header. The solver version is "not recorded" until #171 lands.
- **Alternatives**: Building the exports in the browser: rejected, scripts and agents need
  them too (REQ-RS-100), and the server's numbers are then the only ones. A template engine
  (Jinja2): rejected, one page does not justify a dependency.

## R11 Chart in the frontend

- **Decision**: An own Angular component `ResultChartComponent` that draws SVG: axes with
  quantity and unit, ticks at 1, 2 or 5 × 10ⁿ, the force axis always including zero, one
  polyline per curve, a marker at the peak, a hatched band "not computed" from the travel
  reached to the total travel (REQ-RS-051, REQ-RS-052), and a focusable point list: arrow
  keys move between points and a tooltip shows travel and force (REQ-RS-056). Curves differ
  by colour, dash pattern and marker shape (REQ-RS-062, REQ-RS-082). A text alternative
  (`<title>`/`aria-describedby`) and a table view of every point are part of the component
  (REQ-RS-080, REQ-RS-081).
- **Colours**: four new tokens `--app-chart-1` … `--app-chart-4` in `_theme.scss`, as
  `light-dark()` pairs (spec 007, REQ-DL-017). They avoid honey, which is reserved for the
  selected part (REQ-DL-021). Measured contrast against the page background (`#f3f7f7` /
  `#11181a`): light `#00727a` 5.3, `#005cbb` 6.0, `#a3460b` 5.7, `#7b3fa6` 6.3; dark
  `#a3cfcb`, `#abc7ff`, `#ffb68f`, `#dcb8ff` all 10.6, above the 3:1 for graphics. Dash
  patterns: solid, `6 4`, `2 3`, `8 3 2 3`.
- **Rationale**: The chart has one kind of plot (lines over one axis), at most four curves of
  a few hundred points; an own component is some hundred lines, fully accessible and themed
  with the existing tokens, and needs no ADR (AGENTS.md rule 6).
- **Alternatives**: A chart library (Chart.js, ECharts, D3): rejected, each needs an ADR, a
  canvas chart needs a separate accessible layer, and D3 alone does not give the keyboard
  model either.

## R12 3D view (P3, stretch goal)

- **Decision**: The adapter gets `read_states(output_dir, *, max_bytes) -> StoredStates`: it
  reads FEBio's plot file (`.xplt`, the binary chunk format) with `struct` from the standard
  library and returns, for every stored state, its time, the node displacements and, per
  element and facet, von Mises stress and contact pressure. The results module turns time
  into travel (R3) and serves one state at a time as compact JSON (float32 arrays in base64)
  for the existing three.js viewer (ADR-008). The size limit of REQ-RS-008 applies to the
  plot file; above it the run has no 3D result and the curve stays available (REQ-RS-093).
  Spec 010's writer already asks for these fields (REQ-RN-066, REQ-RS-094).
- **Rationale**: No new library; FEBio's format stays in the adapter (Principle V).
- **Risk**: the xplt format is documented only by FEBio's sources. PR 5 starts with a test on
  a real plot file of the contact fixture; if reading it costs more than the stretch goal
  allows, user story 6 is left out of the first release, as the spec allows.

## R13 Reading rules version

- **Decision**: An integer `READING_RULES = 1` in `results/internal/reading.py`, stored with
  every result and stated in the exports (REQ-RS-006). It is raised by any change to R2 to R5
  that can change a number. A test pins the reference outputs to their values, so a change
  that forgets to raise it fails.

## R14 Logging

- **Decision**: One event `result_read` per reading with `run_id`, `trigger` (`run_final`,
  `sweep`, `read_again`), `outcome` (`available`, `not_available`, `no_result`, `stored_nothing`),
  `reason_code` and `duration_ms` (REQ-RS-103). No file contents, paths outside
  `STORAGE_DIR`, or user texts. "Read again" requests also log `result_read_requested` with
  `run_id` and `account_id`.

## R15 Settings

- **Decision**: `RESULTS_MAX_STEP_VALUES_BYTES` (default 64 MiB) and
  `RESULTS_MAX_STATES_BYTES` (default 2 GiB, used from PR 5 on) in `core.config.Settings`,
  `.env.example` and [contracts/configuration-and-logs.md](contracts/configuration-and-logs.md)
  (REQ-RS-008). The defaults are some thousand times the reference case's step values and
  about ten times its plot file; the operator can lower them.
  `RESULTS_READING_MAX_WAIT_SECONDS` (default 1800 s, as for mesh generation) is how long a
  reading may wait in the queue before it counts as lost (R7).

## R16 Delivery

- **Decision**: Five pull requests, each with its own acceptance tests:
  1. **Reading and the API** (#107): adapter `read_step_values`, `results` table and
     migration, reading job, callback and sweep, state rules, `getRunResult`,
     `readRunResultAgain`, the reference test of REQ-RS-110, ownership-guard entry.
  2. **Result screen and curve export** (#108): chart component and tokens, result screen
     with the key values, marks, states and "Read again", accessibility, CSV of a run.
  3. **Comparison** (new issue): comparison API with differences and input differences,
     the comparison screen, choosing runs, the comparison CSV.
  4. **Report** (#109, P3).
  5. **3D view** (#109, P3, stretch goal).

  PR 2 and PR 3 can be built in parallel once PR 1 is merged. PR 2 needs the run list of
  spec 010's PR 4 (#106) for its entry point; until then the result screen is reached by its
  address only.
- **Rationale**: The order of the spec's assumption; each PR is reviewable on its own and
  ends with a usable step.

## R17 New dependencies

- **Decision**: None, in backend or frontend, so AGENTS.md rule 6 asks for no ADR. The periodic
  calls need one for another reason, the Celery settings (R6).
