# Feature Specification: Running a Simulation

**Feature Branch**: `010-simulation-run`

**Created**: 2026-12-18

**Status**: Approved (2026-12-21, review of pull request 135)

**Input**: User description: "Spec 010: running a simulation (issue #45). From a setup that is
ready (spec 003) and has a ready mesh (spec 009) to a finished FEBio run, through the job queue
and the solver runtime of spec 008, with progress, cancellation, an automatic retry, a partial
result and a run history per setup. User stories match #103 (generate the solver input), #104
(run it through the solver adapter and collect the output), #105 (simulation job and interface:
start, state, cancel, snapshot) and #106 (start and follow a run in the workspace)."

**Sources**: issue #45 and its hand-over notes from spec 003 (T097) and #43; the answers on
#44 (what the mesh step hands over); spec 003 (setup, loads, contacts, held-stiff parts,
readiness, materials, research R11 and R13); spec 006 (ownership); spec 008 (FEBio solver
runtime, merged with pull request 127); spec 009 (mesh generation, pull request 137); ADR-013 (mesher) and
ADR-014 (wedge model, fallback steps) from solver spike 2 (#42); the sharp-corner study (#117);
issue #97 (scope of the wedge model).

## Clarifications

### Session 2026-12-18 (grilling before the spec)

- Q: Which part of the model does the mesh step build, and which part does this feature
  build? → A: Spec 009 hands over a solid mesh of every part, and for a sector mesh its angle
  and axis, in the coordinates of the uploaded geometry, in mm. This feature builds
  everything else of the model: rigid parts, the interference fit, the seating move,
  contacts, loads, steps, solver settings and the solver input (answers on #44).
- Q: Can a full 3D mesh (spec 009, REQ-ME-013) be simulated? → A: Yes, after a warning the
  user confirms: the run can take long, the model cannot be made simpler, and the result is
  not validated. It is refused if parts overlap at the start, because no way of resolving an
  interference fit in full 3D has been measured (REQ-RN-014, REQ-RN-015). After the review
  of pull request 135: full 3D runs are switched off by default and only offered where the
  operator of the platform has switched them on (REQ-RN-016), because every seal setup has an
  interference fit, a full 3D run can hold the only solver worker for hours, and tetrahedral
  meshes overestimate the force by about 75 % (ADR-013).
- Q: Which of ADR-014's fallback steps are in scope? → A: Roles of the parts taken from the
  setup, the automatic retry (step 2) and the partial result (step 4). A tilted assembly, a
  face or axial seal, and a half or full model of hexahedra (step 3) are out of scope. This
  settles #97.
- Q: How does a run keep a mesh that never changes, when spec 009 keeps one mesh per setup
  and replaces it? → A: The run copies the mesh, a snapshot of the setup and the generated
  solver input into its own storage when it starts (REQ-RN-030).
- Q: Which parts become rigid? → A: Every part that is "held stiff" (REQ-SI-057). Every other
  part is a deformable solid. Stiffness compared with the seal plays no role (REQ-RN-003).
- Q: Does this feature produce the force–displacement curve? → A: No. It stores the raw
  solver output, the log excerpt and the run's metadata. Reading the output into a curve
  belongs to the results feature (#46, #107).
- Q: Who may start, cancel, delete and see runs? → A: As for every other change of a setup in
  spec 006, and in the groups specification when it is approved (pull request 133).
- Q: Are there rules for which run goes first? → A: No. Runs wait in the job queue in the order
  they were started; each solver worker runs one at a time (REQ-SR-021). Priority and
  scheduling are separate issues (#90, #92).
- Q: Is the time limit derived from an estimated run time? → A: Not in this feature. Each run
  gets a configured maximum, one for sector runs and a larger one for full 3D runs. Estimating
  the run time is a separate issue, because the estimates must first be shown to be reliable.
- Q: May one setup have several runs? → A: Yes, but only one run per snapshot and settings
  that is waiting, running, retrying or finished. A failed, incomplete or cancelled run does
  not block starting the same inputs again (REQ-RN-024; active runs added after the review of
  pull request 135, so that "one run per snapshot" also holds while runs are active).
- Q: What happens when a run fails? → A: The system retries once, automatically, with the
  sharp-corner settings of #117, and names the change in the result. If the retry fails too,
  the user may change three settings and start a new run, or leave the run as incomplete with
  its partial result (REQ-RN-040 to REQ-RN-047).
- Q: Should the retry settings be offered as fixed levels or as fields? → A: As fields, with
  limits, filled in with the values of the retry that failed (REQ-RN-044).
- Q: Should the system look for sharp corners before the start? → A: Yes. If a sharp corner of
  a rigid part can be reached by a deformable part, the start confirmation warns about it and
  the run starts with the sharp-corner settings straight away (REQ-RN-021).
- Q: Can a run start while the readiness report has warnings, and can the setup be edited
  while it runs? → A: Yes to both. The start confirmation lists the warnings, and the run
  list says when a setup has changed since a run (REQ-RN-022, REQ-RN-033).
- Q: What does a waiting run show? → A: Only "waiting for a free worker", with no queue
  position or expected start (REQ-RN-052).

### Review of pull request 135 (2026-12-21)

- A lost worker (`worker_lost`, for example at every deployment to staging) is not a model
  problem: the attempt is repeated once with the same settings by the scheduler, and does not
  count as the retry (REQ-RN-048). A killed solver (`solver_killed`) is not retried, like the
  time limit (REQ-RN-040).
- The reasons and the stop operation follow spec 008 as merged (REQ-SR-034, REQ-SR-037,
  REQ-SR-076); every run uses the default stall timeout (REQ-RN-038).
- What the solver writes for the results feature is a requirement, with units; output files
  hold sector values and the metadata the force scale factor (REQ-RN-005, REQ-RN-066).
- The run step says that the mesh size of a held-stiff part has no effect (REQ-RN-067), and
  file sizes are recorded, logged and shown (REQ-RN-062).

### Analysis of the sharp-corner path (2026-12-30)

- The corner check finds the second example model's housing corner (0.130 mm inside the
  seal's band, #117), so a run started through the start confirmation uses the sharp-corner
  settings from its first attempt and is not retried. SC-004 therefore covers both ways the
  settings are reached: after the corner warning, and by the automatic retry of a run with
  default settings.
- Only rigid parts with a prescribed movement are checked for corners: the seal slides over
  them, while a seat touches the seal from the start through the interference fit
  (REQ-RN-013).
- A corner counts as reachable only when it lies at least 0.02 mm inside the seal's band, so
  that the reference case, whose lead-in opens 3 µm outside it, does not get a warning from a
  change of a few µm in its sections (research R4).
- The sharp-corner settings include two-pass contact, as measured in #117; it changes the
  force by 4 to 6 % on the second model, so the result names it (REQ-RN-041, REQ-RN-042).
- An attempt that could not be prepared is not retried (REQ-RN-040).

## User Scenarios & Testing *(mandatory)*

The user is the product designer of spec 003: they know the component but are not a
simulation expert. "Run" below means one simulation of one setup: the solver input generated
from a snapshot of the setup and its mesh, solved by FEBio in a solver worker (spec 008).
"Deformable part" means a part that is not "held stiff" (REQ-SI-057). "Validated" means that
the model and settings used are those checked against the reference case (REQ-RN-065).

### User Story 1 - Generate the solver input from a setup and its mesh (Priority: P1)

The system turns a ready setup with a ready mesh into a complete solver input: materials in
the solver's units, held-stiff parts as rigid bodies, the interference fit, the seating move,
contacts with friction, the prescribed movement and the default solver settings. For the
reference case the generated input is equivalent to the model of solver spike 2.

**Why this priority**: Nothing can run without it, and it carries most of the engineering
knowledge of the spikes. It can be built and tested before any solver worker exists.

**Independent Test**: Generate the input for the reference case and check, without running
the solver, that it contains every part with the right material values, the rigid parts, an
interference of 0.120 mm, the contacts with their friction, the 4.0 mm movement and the
default settings.

**Acceptance Scenarios**:

1. **Given** the reference case with a ready 3° sector mesh, **When** the solver input is
   generated, **Then** the O-ring is a deformable part with the Yeoh values of spec 003 in the
   solver's units, Housing and Seating are rigid, and the input applies symmetry on both cut
   planes of the sector.
2. **Given** the same setup, **When** the input is generated, **Then** the interference between
   the O-ring and its seat is found as 0.120 mm ± 0.005 mm, the seat starts moved inward by it
   and moves back to its true position in the first step, and the O-ring is moved onto the
   flank the moving part will push it to.
3. **Given** a setup whose contact has a coefficient of friction of 0.05, **When** the input
   is generated, **Then** the friction is at most 0.01 while the seal is seated and reaches
   0.05 before the moving part reaches the seal.
4. **Given** a setup in which every part is held stiff, **When** a run is started, **Then** it
   is refused with the reason that at least one part must be deformable.
5. **Given** a setup with a contact between two deformable parts, **When** the input is
   generated, **Then** the contact is included and the run's result is marked "not validated:
   contact between two deformable parts".

---

### User Story 2 - Run the input through the solver and keep its output (Priority: P1)

The generated input is handed to the solver adapter of spec 008. While it runs, the progress
is reported as the travel reached. When it ends, the system keeps the solver's output files,
the log excerpt and what the run used.

**Why this priority**: It turns a generated input into a result that the results feature
(#46) can read.

**Independent Test**: Run the reference case for friction 0.01 in a solver worker and check
that it reaches the full travel, its output files are kept with the run, and its peak force
is within 5 % of the reference.

**Acceptance Scenarios**:

1. **Given** the generated input of the reference case, **When** it is run, **Then** the run
   reaches 4.0 mm of travel with normal termination, and its output files, log excerpt and
   metadata are kept with the run.
2. **Given** a running run, **When** the solver reports a converged time step, **Then** the
   run's progress shows the travel reached against the total travel.
3. **Given** a run that ended, **When** its metadata is read, **Then** it names the model (sector
   with its angle, or full 3D), every automatic change to the geometry or the settings, the
   settings used, and the largest penetration of a deformable part into a rigid part.

---

### User Story 3 - Start, cancel and keep runs of a setup (Priority: P1)

The owner starts a run from a ready setup. The start is confirmed at once and the run waits
for a free worker. The owner can cancel it, and later delete it. Each run keeps what it was
started with, so changing the setup afterwards does not change the run.

**Why this priority**: It makes the run a product feature: started through the documented
interface, safe against later edits, and never inside a web request.

**Independent Test**: Through the interface, start a run, change the setup's friction, start a
second run, cancel the first and check that each run keeps its own inputs and state.

**Acceptance Scenarios**:

1. **Given** a ready setup with a ready mesh, **When** the owner starts a run, **Then** the start
   is confirmed within 2 seconds and the run shows "waiting".
2. **Given** a setup that is not ready, or whose mesh is missing, generating, failed or out of
   date, **When** a run is started, **Then** it is refused with the reason and a way to fix it.
3. **Given** a finished run, **When** the owner starts a run with the same setup, mesh and
   settings, **Then** it is refused and the message links to the finished run.
4. **Given** a waiting or running run, **When** the owner cancels it, **Then** the run shows
   "cancelled" and no solver process is left behind (REQ-SR-033).
5. **Given** a running run, **When** the owner changes the setup's friction, **Then** the run
   continues with the friction it was started with, and the run list says the setup has
   changed since.
6. **Given** a user who may not change the setup (spec 006), **When** they start, cancel or
   delete a run, **Then** it is refused; they can still see the setup's runs.

---

### User Story 4 - Recover from a failed run (Priority: P2)

A run stops before the full travel, for example at a sharp edge of a housing. The system
retries once with settings that round sharp corners. If the retry also stops, the designer
sees how far it got and why, and can either change three settings and start again, or leave
the run as incomplete.

**Why this priority**: The second example model fails with the default settings (#117).
Without a retry and a partial result, the designer gets nothing from such a setup.

**Independent Test**: Start the second example model and check that the start confirmation
warns about the corner and the run finishes on its first attempt with the sharp-corner
settings. Run its input with default settings and check that the first attempt stops, the
retry runs automatically and its result names the changes. Force a second failure and check
that the user can change the settings or leave the run as incomplete.

**Acceptance Scenarios**:

1. **Given** a run whose first attempt ends without normal termination, **When** it fails,
   **Then** the run shows "retrying" and is solved once more with the sharp-corner settings,
   and the result names those settings and is marked "settings changed, not validated".
2. **Given** a retry that also ends early, **When** it fails, **Then** the run shows
   "incomplete" with the travel reached, the reason, the log excerpt, and two choices: change
   settings, or leave it.
3. **Given** an incomplete run, **When** the owner chooses to change settings, **Then** the
   form shows the corner rounding radius, the contact penalty and the largest step, each
   filled in with the retry's values and explained in one plain sentence.
4. **Given** that form, **When** the owner starts with changed values, **Then** a new run starts,
   linked to the incomplete one, and its result is marked "settings changed by the user, not
   validated" with the values used.
5. **Given** an incomplete run that was left, **When** the owner opens it later, **Then** it
   still offers to change settings.
6. **Given** a setup in which a rigid part has a sharp corner the seal can reach, **When** the
   owner starts a run, **Then** the start confirmation warns about the corner and the run
   starts with the sharp-corner settings.

---

### User Story 5 - Start and follow a run in the workspace (Priority: P2)

In the setup's workspace, the designer starts a run, confirms the warnings that apply, and
follows it: waiting, running with the travel reached, finished, incomplete, failed or
cancelled. They can leave the page and come back. A list shows every run of the setup.

**Why this priority**: The interface of User Story 3 is enough for tests and agents; designers
need the screens.

**Independent Test**: In the browser, start a run of the reference case, leave the page,
return, and see the run progress to "finished"; check the run list and the accessibility
checks.

**Acceptance Scenarios**:

1. **Given** a ready setup, **When** the owner chooses to start a run, **Then** a confirmation
   lists every readiness warning, the full 3D warning and any sharp corner, and the run
   starts only after the owner confirms.
2. **Given** a waiting run, **When** it is shown, **Then** it says "waiting for a free worker"
   and nothing about a position or expected start.
3. **Given** a running run, **When** the solver advances, **Then** the screen shows the travel
   reached without a reload.
4. **Given** a failed or incomplete run, **When** it is shown, **Then** the reason and the log
   excerpt are shown; for a finished run the log excerpt is not shown by default.
5. **Given** a setup with runs, **When** its run list is shown, **Then** every run appears with
   its state, start time, duration, model, the marks of REQ-RN-063, and whether the setup has
   changed since.

---

### User Story 6 - Run a full 3D mesh after a warning, where switched on (Priority: P3)

A setup that is not a body of revolution is meshed in full 3D (spec 009). By default such a
setup cannot be simulated. Where the operator of the platform has switched full 3D runs on,
the designer may run it after a warning that it can take long, cannot be made simpler, and is
not validated.

**Why this priority**: It lets designers try geometries outside the wedge model without
promising a result, as long as no interference fit has to be resolved. It is off by default
because seal setups almost always have an interference fit and a full 3D run can hold the
only solver worker for hours.

**Independent Test**: With full 3D runs switched off, start a run of a setup with a full 3D
mesh and check the refusal. Switch them on, start a run whose parts do not overlap, confirm
the warning, and check the result's marks; start one whose parts overlap and check the
refusal.

**Acceptance Scenarios**:

1. **Given** full 3D runs are switched off (the default), **When** the owner starts a run of a
   setup with a full 3D mesh, **Then** it is refused with the reason that this geometry cannot
   be simulated yet, because only bodies of revolution are supported.
2. **Given** full 3D runs are switched on and a setup with a full 3D mesh, **When** the owner
   starts a run, **Then** the
   confirmation warns that the run can take up to the configured full 3D maximum, that the
   model cannot be made simpler and that the result is not validated.
3. **Given** full 3D runs are switched on and a full 3D setup whose parts overlap at the
   start, **When** a run is started,
   **Then** it is refused with the reason that an interference fit can only be simulated for a
   sector model.
4. **Given** a finished full 3D run whose mesh contains tetrahedra, **When** its result is shown,
   **Then** it is marked "full 3D, not validated" and says that tetrahedral elements can
   overestimate the force considerably.

---

### Edge Cases

- The setup's mesh is generated again while a run is waiting or running: the run keeps its
  copy and is not affected.
- A new geometry is uploaded while a run is waiting or running: the run continues with its
  snapshot, and the run list says the setup has changed since (REQ-RN-033, REQ-RN-035).
- The setup is deleted while a run is waiting or running: the run is cancelled, and all runs
  of the setup and their files are deleted with it (REQ-RN-035).
- The solver worker is stopped during a run, for example by a deployment to staging, which
  ends every running simulation (spec 008, "worker lost"): nothing was wrong with the model,
  so the attempt is repeated once with the same settings and does not count as the retry
  (REQ-RN-048). If the repeat is lost too, the run ends and tells the designer to start it
  again.
- The solver is killed at the memory limit (`solver_killed`, REQ-SR-037): other contact
  settings would not help, so it is not retried (REQ-RN-040).
- A run reaches its maximum run time: the attempt fails with the reason "time limit reached"
  and is not retried, because a retry would take at least as long.
- A run stalls (`solver_stalled`, REQ-SR-034): the attempt fails and is retried as any other
  early end.
- The run's first attempt already used the sharp-corner settings (REQ-RN-021): its retry uses
  the same settings, so the system skips the retry and offers the choices of REQ-RN-043 at
  once.
- A run is cancelled during the retry: it shows "cancelled", not "incomplete".
- An attempt ends with normal termination but before the full travel: it counts as a failure.
- No solver worker is running: the run stays "waiting" and the page stays usable.
- Two users try to start the same snapshot at the same moment: one run starts, the other start
  is refused as a duplicate (REQ-RN-024, REQ-RN-037).
- The setup has a force on a part instead of a prescribed movement: the travel is then not
  known in advance, and progress is shown as the share of the simulation time.
- A part has both a prescribed movement and a force, or a force in a direction in which it is
  fixed: the run is refused and the reason names the part (REQ-RN-018). The user removes the
  force or releases the part.

## Requirements *(mandatory)*

Requirements use EARS notation. REQ-IDs have the form `REQ-RN-NNN` (RN = Run) and MUST be
referenced by the tests, commits and pull requests that implement them.

### Functional Requirements

**Model and solver input**

- **REQ-RN-001**: When a run is started, the system shall generate one solver input from the
  run's snapshot of the setup (REQ-RN-030) and the run's copy of the mesh, without any input
  from the user beyond the setup.
- **REQ-RN-002**: The system shall convert every material assignment to the solver's form and
  units: linear elastic from E and ν; Neo-Hooke from C10 and K; Mooney-Rivlin from C10, C01
  and K; Yeoh from its coefficients and K; and density for every material (spec 003, research
  R11). The meaning of each solver parameter shall be verified by a test that compares a
  single-element model with its analytical response for each material model.
- **REQ-RN-003**: The system shall model every part that is "held stiff" (REQ-SI-057) as a rigid
  body, represented by its surface where a deformable part can reach it, and every other
  part as a deformable solid using that part's mesh from spec 009.
- **REQ-RN-004**: If no part of a setup is deformable, then the system shall refuse to start the
  run with the reason that at least one part must be deformable.
- **REQ-RN-005**: Where the mesh is a sector (REQ-ME-013), the system shall constrain both cut
  planes of every deformable part as planes of symmetry, and shall record with the run the
  force scale factor 360° divided by the sector angle (1 for a full 3D model); the output
  files hold the values of the modelled sector (REQ-RN-066).
- **REQ-RN-006**: The system shall apply each fixation and prescribed movement of the setup to
  its part, and each force to its part, with the directions and sizes of spec 003; a part
  with a prescribed movement shall move by exactly that vector, in the second step
  (REQ-RN-009). In a sector model, movements and forces act along the axis only (REQ-RN-017).
  A force in a direction in which its part is held is refused (REQ-RN-018).
- **REQ-RN-007**: The system shall define a contact with friction for each contact of the setup
  (REQ-SI-060), and for no other pair of parts.
- **REQ-RN-008**: Where the mesh is a sector and the sections of the two parts of a contact
  overlap at the start, the system shall find the interference as the smallest radial
  movement of the rigid part's section that removes the overlap, to within 0.005 mm, and shall
  start that part moved inward by the interference plus 0.02 mm and move it back to its true
  position in the first half of the first step.
- **REQ-RN-009**: The model shall have two steps: the first fits and seats the deformable parts
  (interference, seating of each deformable part onto the flank the moving part will push it
  to, friction of at most 0.01); the second applies the prescribed movements and forces of the
  setup, and the friction of each contact shall reach the setup's value before the moving part
  reaches the deformable part.
- **REQ-RN-010**: The system shall use default solver settings that are the same for every run
  with default settings (static analysis, convergence tolerances, time stepping with a largest
  step expressed as travel, contact penalty, corner treatment) and record them with the run.
  The default values are those of ADR-014 and are stated in the plan.
- **REQ-RN-011**: The generated input for the same snapshot, mesh and settings shall be
  identical each time it is generated.
- **REQ-RN-012**: Where a contact joins two deformable parts, the system shall include it and
  mark the run's result "not validated: contact between two deformable parts".
- **REQ-RN-013**: When the user asks to start a run, the system shall check the setup's current
  inputs in the background, before showing the start confirmation: for sharp corners of rigid
  parts with a prescribed movement that a deformable part can reach during the movement,
  using a fixed, repeatable rule stated in the plan (research R4); where the mesh is full 3D,
  for contact partners that overlap at the start (REQ-RN-015); for a setup without a
  deformable part (REQ-RN-004); where the mesh is a sector, for movements and forces across
  the axis (REQ-RN-017); and for forces that cannot act (REQ-RN-018).
- **REQ-RN-014**: Where the mesh is full 3D, the system shall generate the input without
  symmetry and without an interference step, and mark the result "full 3D, not validated";
  where the mesh contains tetrahedral elements, the mark shall add that they can overestimate
  the force considerably.
- **REQ-RN-015**: If the mesh is full 3D and the two parts of a contact overlap at the start,
  then the system shall refuse to start the run with the reason that an interference fit can
  only be simulated for a sector model.
- **REQ-RN-016**: If the mesh is full 3D and the operator of the platform has not switched full
  3D runs on (REQ-RN-059; off by default), then the system shall refuse to start the run with
  the reason that this geometry cannot be simulated yet, because only parts that are bodies of
  revolution about one common axis are supported, and shall not show the full 3D warning.
- **REQ-RN-017**: If the mesh is a sector and a prescribed movement or a force of the setup has
  a component across the axis of revolution larger than 1e-6 mm or 1e-6 N, then the system
  shall refuse to start the run with the reason that a sector model can only move parts and
  take forces along the axis, naming the part. A sector stands for the whole ring, so a
  movement or force across the axis has no meaning in it. A full 3D model takes the whole
  vector (REQ-RN-006).
- **REQ-RN-018**: If a force of the setup has a component larger than 1e-6 N in a direction in
  which its part is held, then the system shall refuse to start the run with the reason that
  the force cannot act, naming the part. A part with a prescribed movement is held in every
  direction, and a part with a fixation in the fixed directions. The solver would ignore such
  a force, and the result would look as if it had been applied. A force in a direction in
  which the part is free is applied (REQ-RN-006). A held-stiff part that touches no deformable
  part is left out of the model and listed in the automatic changes; a force on it is not
  refused. This check runs before the one of REQ-RN-017, so an oblique force on a held part is
  refused once, with the reason that settles it.

**Starting a run**

- **REQ-RN-020**: The system shall start a run only while the setup is "ready" (REQ-SI-081) and
  its mesh state is "ready" (spec 009); otherwise it shall refuse with the reason (setup not
  ready, no mesh, mesh generating, mesh failed, mesh out of date) and a link to where it can
  be fixed.
- **REQ-RN-021**: If the check of REQ-RN-013 finds a reachable sharp corner, then the start
  confirmation shall name the part and say that the lead-in may be too small, and the run's
  first attempt shall use the sharp-corner settings (REQ-RN-041).
- **REQ-RN-022**: Before a run starts, the start confirmation shall list every warning of the
  readiness report, the full 3D warning (REQ-RN-023) and any sharp corner (REQ-RN-021), and
  the run shall start only when the user confirms. Through the programming interface the
  confirmation is an explicit field of the start request.
- **REQ-RN-023**: Where the mesh is full 3D and full 3D runs are switched on (REQ-RN-016), the start confirmation shall say that the run can
  take up to the configured full 3D maximum run time, that the model cannot be made simpler,
  and that its result is not validated.
- **REQ-RN-024**: If a run of the setup that is waiting, running, retrying or finished has the
  same snapshot, mesh and settings as a new start, then the system shall refuse the start and
  name that run. Runs that are failed, incomplete or cancelled shall not block a new start.
- **REQ-RN-025**: When the user starts a run, the system shall confirm the start within
  2 seconds, show the run as "waiting", and solve it in a solver worker (spec 008), never
  within the request.
- **REQ-RN-026**: The system shall let several runs exist for one setup at the same time; runs
  wait in the job queue in the order they were started.
- **REQ-RN-027**: If no check of REQ-RN-013 exists for the setup's current inputs, or the user
  has not confirmed it, then the system shall refuse the start with the reason.

**Run data and lifecycle**

- **REQ-RN-030**: When a run is started, the system shall store with the run a snapshot of every
  setup input it uses (geometry reference, parts, materials and their values, fixations,
  movements, forces, contacts, mesh sizes), a copy of the mesh and, once generated, the
  solver input, so that later changes to the setup or its mesh do not change the run.
- **REQ-RN-031**: A run shall have one of the states "waiting", "running", "retrying",
  "finished", "incomplete", "failed" and "cancelled". "Finished" means the full travel (or
  simulation time) was reached with normal termination; "incomplete" means every attempt
  ended early after at least one converged step; "failed" means no step converged or the run
  could not be prepared.
- **REQ-RN-032**: When an attempt ends, the system shall keep with the run the solver's output
  files (REQ-SR-014), the log excerpt, the travel reached, the reason if it ended early, the
  run time and the metadata of REQ-RN-063. This includes an attempt that reaches the time
  limit (REQ-RN-038) or is ended by an error in the platform (REQ-RN-039).
- **REQ-RN-033**: While a setup input of REQ-RN-030 differs from a run's snapshot, the run list
  shall say that the setup has changed since that run.
- **REQ-RN-034**: When the user cancels a waiting, running or retrying run, the system shall
  stop it with the solver adapter's stop operation (REQ-SR-076) and show it as "cancelled".
  A run whose last attempt ends with normal termination at the full travel before the stop
  takes effect shall be shown as "finished".
- **REQ-RN-035**: When a setup is deleted, the system shall cancel its active runs and delete all
  its runs and their files. Any other change of the setup, including a new geometry
  (REQ-SI-018) or a deleted or regenerated mesh, shall not change its runs.
- **REQ-RN-036**: The system shall let the user delete a run that is finished, incomplete,
  failed or cancelled, with its files, and shall refuse to delete an active run with a
  message to cancel it first.
- **REQ-RN-037**: If two requests of this feature for the same setup arrive at the same time,
  then the system shall apply them one after the other, as in REQ-SI-096.
- **REQ-RN-038**: Each run shall have a maximum run time from configuration: one value for
  sector runs and a larger one for full 3D runs (REQ-SR-040). If an attempt reaches it, then
  the attempt shall end with the reason "time limit reached". The system shall stop the solver
  early enough before the job's maximum run time that the attempt's output is kept and the
  run ends (REQ-RN-032). Every run uses the solver runtime's default stall timeout
  (REQ-SR-034, REQ-SR-043).
- **REQ-RN-039**: If an error in the platform, other than an input that cannot be prepared
  (REQ-RN-001), ends an attempt, then the system shall end the attempt with the code
  `platform_error` and the reason "an error in the platform stopped the attempt" followed by
  the error message, keep what the solver wrote (REQ-RN-032), and end the run.

**Retry, changed settings and partial result**

- **REQ-RN-040**: If an attempt with default settings ends without reaching the full travel
  because the solver ended early or stalled (`solver_stalled`, REQ-SR-037), then the system
  shall show the run as "retrying" and solve it once more with the sharp-corner settings. An
  attempt that was cancelled, reached the time limit (`timeout`), was killed (`solver_killed`),
  lost its worker (`worker_lost`, REQ-RN-048), could not be prepared (`prepare_failed`) or
  was ended by an error in the platform (`platform_error`, REQ-RN-039) shall not lead to this
  retry.
- **REQ-RN-041**: The sharp-corner settings shall round sharp corners of rigid parts by
  0.1 mm, divide rigid profiles into segments of at most 0.03 mm, use two-pass contact and a
  contact penalty of 100, as measured in #117.
- **REQ-RN-042**: The result of an attempt with the sharp-corner settings shall name each
  change ("corners rounded by 0.1 mm, finer rigid profiles, two-pass contact, softer
  contact") and be marked "settings changed, not validated"; the system shall record the
  largest penetration of a deformable part into a rigid part for it.
- **REQ-RN-043**: When the last attempt of a run ends early and no retry follows, the system
  shall show the run as "incomplete" or "failed" (REQ-RN-031) with the travel reached, the
  reason and the log excerpt, and shall offer the owner two choices: change settings and run
  again, or leave the run as it is. This applies whatever settings the last attempt used,
  except to a run that failed because its input could not be prepared.
- **REQ-RN-044**: When the owner chooses to change settings, the system shall offer exactly three
  fields, filled in with the values of the last attempt: corner rounding radius (0 to 0.5 mm),
  contact penalty (10 to 1000), and largest step as travel (0.005 to 0.1 mm), each explained
  in one plain sentence; it shall refuse values outside these limits with the limit.
- **REQ-RN-045**: When the owner starts with changed settings, the system shall start a new run
  with the snapshot of the run it comes from and the new settings, link it to that run, run it
  without an automatic retry, and mark its result "settings changed by the user, not
  validated" with the values used.
- **REQ-RN-046**: A run to which REQ-RN-043 applies shall keep offering to change settings for as
  long as it exists.
- **REQ-RN-047**: The result of an incomplete run shall say that it is incomplete, up to which
  travel its last attempt reached, and why that attempt ended, naming the reason by its code
  (ended early, `solver_stalled`, `timeout`, `solver_killed`, `worker_lost`, could not be
  prepared, `platform_error`) in plain words; the metadata of an incomplete run shall state
  that its highest force is not a peak mounting force.
- **REQ-RN-048**: If an attempt's job fails as `worker_lost` (REQ-SR-032, REQ-SR-036), then the
  system shall start the same attempt again once, with the same settings, without counting it
  as the retry of REQ-RN-040, from a part of the system that keeps running when workers
  restart. If the repeated attempt is lost too, then the run shall end with the reason that the
  solver worker was stopped, for example by an update of the platform, and that the designer
  can start the run again.

**Screens, interface, access and logging**

- **REQ-RN-050**: The system shall let only users who may change the setup (spec 006, and the
  groups specification once approved) start, cancel and delete runs and change settings of an
  incomplete run, and shall refuse every other user as in REQ-OW-021. Every signed-in user who
  may see the setup may see its runs.
- **REQ-RN-051**: Every operation of this feature that starts, cancels or deletes a run shall be
  covered by the ownership check of REQ-OW-060.
- **REQ-RN-052**: While a run is "waiting", the screens shall show "waiting for a free worker"
  and no queue position or expected start time.
- **REQ-RN-053**: While a run is "running" or "retrying", the screens shall show the travel
  reached against the total travel (or the share of simulation time where the setup has no
  prescribed movement), and shall update it and the state without a reload.
- **REQ-RN-054**: The screens shall show the reason and the log excerpt of an incomplete or
  failed run, and shall not show the log excerpt of a finished run unless the user asks for
  it.
- **REQ-RN-055**: The screens shall show a list of the runs of the open setup with each run's
  state, start time, duration, model, marks (REQ-RN-063), whether the setup has changed since
  (REQ-RN-033), and links between a run and a run started from it with changed settings.
- **REQ-RN-056**: The system shall offer every operation of this feature (start, state, list,
  cancel, delete, change settings, output files) through the documented programming
  interface, each in the machine-readable API description; the screens shall use only that
  interface.
- **REQ-RN-057**: The screens of this feature shall follow the accessibility and theme behaviour
  of spec 002, and every action shall be possible by keyboard.
- **REQ-RN-058**: When a run is started, refused, retried, finished, ended early, cancelled or
  deleted, the system shall write one structured log event naming the setup, the run, the
  acting account where there is one, the model, the settings and, where known, the travel
  reached, the run time and the reason. The events shall contain no geometry, mesh or solver
  input content.
- **REQ-RN-059**: The two maximum run times (REQ-RN-038) and whether full 3D runs are switched
  on (REQ-RN-016, off by default) shall be configurable by the operator of the platform as
  platform-wide settings; designers shall not be able to change them.

**Results handed to the results feature**

- **REQ-RN-060**: The system shall make a run's output files, its copy of the mesh and its
  metadata available to the results feature through the run, not through the setup.
- **REQ-RN-061**: The system shall not interpret the output into a force–displacement curve;
  that belongs to the results feature (#46).
- **REQ-RN-062**: The system shall record, for every attempt, the model size (nodes, elements,
  contact pairs), the number of time steps, the run time, the settings and the total size of
  its files, so that a later run-time estimate can be fitted from real runs; the size of a
  run's files shall also be logged and shown in the run list. Runs and their files are kept
  until the user deletes them (REQ-RN-036) or their setup is deleted (REQ-RN-035).
- **REQ-RN-063**: The metadata of every run shall name the model (sector with its angle, or full
  3D), every automatic change to the geometry or settings, the settings used, whether the run
  is validated (REQ-RN-065), and the largest penetration of a deformable part into a rigid
  part where it was recorded.

- **REQ-RN-065**: The system shall mark a run as validated only where it is a sector run that
  finished with default settings (REQ-RN-010), with no automatic or user change to the
  geometry or settings and no contact between two deformable parts; otherwise its result
  shall carry at least one mark that says why it is not validated.

- **REQ-RN-066**: For every converged time step, the output of every attempt shall contain,
  in the values of the modelled sector or full 3D model: the simulation time and the step it
  belongs to (first or second step of REQ-RN-009); the travel of each part with a prescribed
  movement (mm), counted from the start of the second step, so it is 0 during the first step
  (fitting and seating); the reaction force (N, x, y and z) on each rigid part that has a
  fixation or a prescribed movement; the contact gap (mm, positive where the part penetrates
  the surface it touches) and the contact pressure (MPa) of each deformable part's contact
  surfaces; and the displacement (mm) of every node and the Cauchy stress (MPa) of every
  element of the deformable parts. The run's metadata shall hold the force scale factor of
  REQ-RN-005, the units and the simulation time at which the second step begins.
- **REQ-RN-067**: The run step shall say that the mesh size of a held-stiff part has no effect
  on the run, because rigid parts are modelled on the section outline of their geometry
  (REQ-RN-003).

**Specification changes in this feature**

- **REQ-RN-064**: Spec 003's out-of-scope entry "automatic or manual use of symmetries" shall be
  amended to say that the simulation uses a sector model for bodies of revolution (spec 009,
  this specification), and that a tilted assembly, a face or axial seal, and a half model are
  out of scope.

### Key Entities

- **Run**: One simulation of one setup. Has a state (REQ-RN-031), start and end time, the
  account that started it, its snapshot, mesh copy and solver input, its settings, whether
  they are default, sharp-corner or changed by the user, its attempts, its marks and its
  metadata, and optionally the run it was started from with changed settings.
- **Run snapshot**: The setup inputs a run uses, copied at the start (REQ-RN-030). Never
  changes. Used to tell whether the setup has changed since and whether a start duplicates a
  finished run.
- **Attempt**: One solve of a run's input: first attempt or retry. Has its settings, the travel
  reached, the run time, the reason if it ended early, the log excerpt, the output files and
  the model size and number of time steps (REQ-RN-062).
- **Run settings**: The corner rounding radius, profile segment length, contact penalty and
  largest step, plus the fixed defaults of REQ-RN-010. A run with default settings is the only
  kind that can be validated.

### Reference Case

The spec 003 reference case (the project partner's O-ring seal example), with the maximum mesh
sizes of spec 009 and the partner's Yeoh material, is the reference case for this feature's
acceptance tests (Principle II).

Expected outcome for this feature, with default settings and a 3° sector mesh:

- For friction 0.01 and 0.05, the run reaches the full travel of 4.0 mm with normal
  termination and is "finished".
- The interference found is 0.120 mm ± 0.005 mm.
- The peak mounting force is within 5 % of the reference: 3.893 N for friction 0.01 and
  5.177 N for friction 0.05. A tolerance below 5 % is not used while the spread between
  meshes of about 5 % (ADR-014) is not understood.
- The formal validation test of #76 uses this outcome. Runs with any other settings or model
  are not validated.
- Runs of the reference case scatter by about 0.5 % between runs, and the default run at
  friction 0.05 gave −3.0 % in #119, so the acceptance and validation tests fix the solver's
  thread count.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For the reference case, both friction values reach the full travel and a peak
  force within 5 % of the reference in 100 % of the acceptance runs.
- **SC-002**: On the staging VM (spec 005) with a free solver worker, a reference case run is
  "finished" within 15 minutes of being started.
- **SC-003**: A run start is confirmed within 2 seconds in 100 % of the acceptance tests.
- **SC-004**: The second example model, which stops with default settings (#117), ends
  "finished" with the sharp-corner settings, without any input from the user beyond
  confirming the start: started through the start confirmation, its first attempt uses them
  after the corner warning (REQ-RN-021); started with default settings, the automatic retry
  uses them (REQ-RN-040).
- **SC-005**: Every run that is not validated shows at least one mark that says why, in 100 %
  of the acceptance tests.
- **SC-006**: A designer who has not used the feature before can start a run of the reference
  case and find its state, travel reached and run list without help.

## Assumptions

- Spec 008 (FEBio solver runtime) is approved and merged (pull request 127); this
  specification uses its requirements as numbered on `main`. Spec 009 (mesh generation) is
  under review in pull request 137; where its review changes full 3D meshing or the meshing of
  held-stiff parts, this specification follows in the same way before it is approved.
- The roles of ADR-014 (seal, seat, moving part) follow from the setup: deformable parts are the
  seals; a rigid part in a contact with a seal whose section overlaps it is a seat; a part with
  a prescribed movement is a moving part. More than one of each is allowed.
- The interference search moves the rigid part radially. An axial or face seal, which needs a
  search along the axis, is out of scope (#97).
- The sharp-corner settings are those measured in #117. Other values offered to the user
  (REQ-RN-044) are not measured and are not validated.
- The run time of the reference case on the staging VM (SC-002) follows from 1 to 6 minutes
  measured in spike 2 on a laptop, with margin for the VM's two vCPUs.
- Queue order, priority per user, run-time estimates and notifications are out of scope
  (#90, #92, and a new issue for the run-time estimate).
- Reading the output into a force–displacement curve, charts, comparisons, exports and the 3D
  result view are out of scope (#46, #107 to #109).
- The groups specification (pull request 133) may widen who can change a setup; this feature
  follows whatever spec 006 and that specification allow, without its own rules.
