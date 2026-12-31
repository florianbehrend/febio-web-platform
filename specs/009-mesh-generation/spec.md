# Feature Specification: Mesh Generation

**Feature Branch**: `009-mesh-generation`

**Created**: 2026-12-09

**Status**: Approved (2026-12-24, merge of pull request 137)

**Input**: User description: "Spec 009: mesh generation from a ready setup (issue #44). Goal: a designer generates a finite-element mesh from a setup that is ready (spec 003), using each part's max_mesh_size_mm, and sees mesh statistics and a 3D preview in the workspace before any simulation runs. Scope: mesh all parts of a ready setup with the mesher from #42 (ADR-013, do not name a library in the spec), honouring each part's max_mesh_size_mm; meshing runs as a job, progress and failure are reported the same way as the geometry import (spec 003); apply the idealisation decided in #42 (wedge with symmetry planes, rigid steel parts) only if it belongs to meshing, otherwise state it as out of scope; mesh statistics (element count, node count, element types, a quality measure) and a 3D mesh preview in the workspace; what happens to an existing mesh when the geometry, a part, a material assignment or a mesh size changes; readable errors when meshing fails; only the setup owner may generate or delete a mesh (spec 006). Acceptance: the spec 003 reference case (Seating 1.0 mm, Housing 0.4 mm, O-Ring 0.1 mm) meshes successfully within a stated time on the staging VM (spec 005). Out of scope: running FEBio, writing solver input files, results, contact definition."

**Sources**: issue #44; spec 003 (User Story 6, REQ-SI-070 to REQ-SI-072, Reference Case);
spec 006 (ownership); ADR-013 (mesher) and ADR-014 (wedge idealisation) from spike 2
(`spikes/042-mesher-idealisation/`, #42).

## Clarifications

### Session 2026-12-09

- Q: Is each part meshed in full 3D, or is an axisymmetric setup meshed as a sector? → A: A
  setup whose parts are all solids of revolution about one common axis, and whose loads
  point along that axis, is meshed as a sector of the configured angle (default 3°). The
  maximum mesh size applies within the cross-section. A part that is not a solid of
  revolution is refused in v1 (REQ-ME-013). Spec 003's exclusion of symmetries is narrowed
  accordingly.
- Q: Are "held stiff" parts meshed as solids or only on their surfaces? → A: As solids, like
  every other part, so that the mesh does not depend on the boundary conditions
  (REQ-ME-006).
- Q: Within what time must the reference case mesh be ready on the staging VM? → A: 2 minutes
  (SC-001).
- Q: If every part is a solid of revolution but a prescribed movement or force is not along
  their common axis, is the setup still meshed as a sector? → A: No. A sector is used only
  when every prescribed movement and force points along the common axis. A sideways load is
  refused in v1 with a readable reason. Half and full hexahedral models (ADR-014 step 3)
  and free tetrahedra are out of scope. Fixations do not affect the choice. A change of
  direction that takes a load off the axis makes an existing mesh out of date
  (REQ-ME-013, REQ-ME-050).
- Q: When a new generation fails but the setup already has a mesh, what is the mesh state? →
  A: The previous mesh keeps its state ("ready" or "out of date") and the failure is shown
  as a neutral note until dismissed or until the next generation starts; only a setup
  without a previous mesh shows "failed", as an error (REQ-ME-027), as for a failed upload
  in spec 003 (REQ-SI-104).
- Q: Who may change the sector angle? → A: Only the operator of the platform, as one
  platform-wide setting; designers cannot change it per setup (REQ-ME-067).
- Q: When is a mesh too large for the 3D view? → A: When its surface has more elements than
  a configurable view limit, set in the plan so that the reference case is well below it
  (REQ-ME-044, REQ-ME-067).

### Session 2026-12-22

- Q: May v1 mesh a general solid with Netgen tetrahedra when the wedge path does not apply?
  → A: No. Linear tetrahedra lock (ADR-013) and a free full-3D model is out of reach for
  the staging VM (ADR-014). Bodies of revolution are always section-then-revolve hex8.
  A part that is not a body of revolution, or whose section touches the axis, is refused
  with a readable reason (REQ-ME-013, REQ-ME-015).
- Q: What happens if a revolved section touches the axis (solid shaft, plug)? → A: The
  generation is refused with a readable reason naming the part. v1 does not insert wedge
  elements at r = 0 (REQ-ME-015).

### Session 2026-12-22 (review of 6df7f70)

- Q: Does v1 mesh a 180° half or a 360° ring for a sideways load? → A: No. Spec 010 puts
  those models out of scope, and at the reference sizes they sit at or above the solver
  budget. v1 meshes only the 3° sector and refuses a sideways load (REQ-ME-013).
- Q: How is the element count estimated for the sector? → A: From each part's stored
  section area divided by the square of its maximum mesh size, times one layer around the
  axis. Full part volume divided by size³ is not used (REQ-ME-012).
- Q: Where do the revolution and axis checks run? → A: During geometry import, in the
  import job, and the result is stored with the geometry. The start request reads those
  stored values only, answers within 2 seconds, and does not parse CAD (REQ-ME-003,
  REQ-ME-016). A geometry imported before this analysis exists is analysed in the
  background; until that finishes, start is refused as "geometry analysis is not ready",
  not as "not a body of revolution".

### Session 2026-12-22 (review of 67d9fd0)

- Q: What revolution tolerance lets the reference case pass? → A: **0.05 mm** on the CAD
  solid. The reference file's third solid measures about 0.024 to 0.031 mm on the
  surfaces, so 0.01 mm and 0.03 mm both refuse it. The check samples points on the CAD
  surfaces, not on a triangulation. A second check compares each solid's volume with the
  volume of its revolved section, within 1 % (REQ-ME-013, REQ-ME-016).
- Q: How is the element limit applied if the start estimate is low? → A: The start still
  refuses when the cheap section-area estimate is over the limit. After meshing, the
  actual element count is checked; if it is over the limit, the generation fails and the
  mesh is not stored (REQ-ME-012). The default limit is 3,000 elements, so that about 6
  equations per hex8 stay under the 20,000 where Skyline becomes slow.
- Q: Which job analyses a geometry imported before revolution analysis existed, and what
  does the user see if it fails? → A: Job type `geometry_revolution_analysis`. Mesh start
  submits it when the stored analysis is missing and still answers within 2 seconds as
  analysis-not-ready. If that job fails, the failure reason is stored; mesh start shows
  that reason and does not say "not a body of revolution". The owner may start again,
  which retries the analysis (REQ-ME-016).

### Session 2026-12-22 (review of a3ef505)

- Q: Which module registers `geometry_revolution_analysis`? → A: `simulation_setup`, the
  same way as `geometry_import`. `geometry` imports no other feature module, including
  `jobs`. The handler calls a public function of `geometry` that runs the CAD check and
  stores the result (ADR-006).
- Q: What happens on mesh start after a failed analysis? → A: The start shows the stored
  analysis-failure reason **and** submits `geometry_revolution_analysis` again. Showing
  the reason without a new job would never retry (REQ-ME-016).
- Q: Does a failed analysis during import fail the import? → A: No. The import still
  succeeds. The analysis-failure reason is stored. Mesh start then shows that reason and
  retries the analysis.
- Q: What if a half-plane section cut returns no face? → A: That is a failed analysis,
  not "not a body of revolution". One reference part can cut at 0° and return no face at
  other angles.

### Session 2026-12-23 (review of afefdcc)

- Q: What happens if the analysis job dies without writing a reason? → A: Each geometry
  stores `analysis_job_id` and allows one active analysis job. If that job is gone,
  failed, or past its time limit while analysis is still missing, the system stores a
  readable analysis-failure reason. A start then shows that reason instead of looping on
  "analysis not ready". The setup response includes the analysis state so the screen can
  see when analysis has finished (REQ-ME-016).
- Q: When does analysis run relative to import take-over? → A: After the setup has taken
  over the new geometry. `process_geometry` does not run the analysis. A crash or timeout
  of the analysis job does not fail a valid import (REQ-ME-016).
- Q: When is a load "along the axis"? → A: When the angle between the load direction and
  the axis, or the opposite of the axis, is at most **1°**. `(0.001, 1, 0)` on a y-axis
  setup is along the axis. The same 1° rule decides refusal and "out of date"
  (REQ-ME-013, REQ-ME-050).
- Q: What is the allowed sector angle? → A: Greater than 0° and at most **10°**. A
  one-layer straight-sided sector has volume `sin(α)/α` of the true sector; at 10° that
  loss stays under the 1 % of REQ-ME-007. Larger angles are refused by the setting
  validator.
- Q: Which nodes does the 0.001 mm rule of REQ-ME-007 check? → A: The nodes of the
  section outline. In a one-layer sector every node lies on a cut plane, so a check
  against "the surface or a cut plane" would check nothing.

## User Scenarios & Testing *(mandatory)*

The user is the same product designer as in spec 003: they know the component but are not a
simulation expert. "Mesh" below means the finite-element mesh of a whole setup: one mesh per
part, generated from the setup's geometry and the parts' maximum mesh sizes (spec 003,
REQ-SI-071).

### User Story 1 - Generate a mesh for a ready setup (Priority: P1)

A designer has finished a setup and the readiness summary says "ready for simulation". They
start the mesh generation. The page confirms at once that the mesh is being generated and
stays usable. When the mesh is finished, the designer sees how many elements and nodes each
part has, which element types were used and how good the element shapes are.

**Why this priority**: The mesh is the first step between a ready setup and a simulation. The
simulation feature cannot start without it, and the designer needs to see that the sizes
they entered produced a sensible mesh.

**Independent Test**: Enter the spec 003 reference case, generate the mesh, and check that the
setup shows a finished mesh with element and node counts, element types and a quality summary
for each of the three parts, and that the mesh is still there after a reload.

**Acceptance Scenarios**:

1. **Given** the reference case reported as "ready for simulation", **When** the owner starts
   the mesh generation, **Then** the start is confirmed at once, the mesh state shows
   "generating", and the page stays usable.
2. **Given** a mesh generation in progress, **When** it finishes, **Then** the mesh state
   shows "ready" with the total numbers of elements and nodes, and for each part its element
   count, node count, element types, maximum mesh size used and a quality summary.
3. **Given** a setup that is "not ready", **When** the owner tries to start the mesh
   generation, **Then** it is refused with a message that the setup must be ready first and
   a way to open the readiness summary.
4. **Given** a mesh generation in progress, **When** the owner starts it again, **Then** it is
   refused with a message that a mesh is already being generated.
5. **Given** a setup owned by someone else, **When** a user opens it, **Then** they see its
   mesh state, statistics and preview, but are not offered to generate or delete the mesh.

---

### User Story 2 - Look at the mesh in 3D (Priority: P1)

The designer opens a 3D view of the finished mesh. They see the element edges on the surface
of every part, can rotate, move and zoom, and can hide parts to see a part that sits inside
another one, such as the O-ring between housing and seating.

**Why this priority**: Numbers alone do not tell a designer whether the mesh is fine enough
where it matters, for example across the O-ring section. Seeing the mesh is how they judge it
before spending time on a simulation.

**Independent Test**: With the reference mesh finished, open the mesh view, hide housing and
seating, and check that the O-ring mesh is shown with its element edges and that selecting
the O-ring in the part list highlights it.

**Acceptance Scenarios**:

1. **Given** a finished mesh, **When** the designer opens the mesh view, **Then** every part
   is shown with the element edges on its surface, and the view can be rotated, moved and
   zoomed.
2. **Given** the mesh view, **When** the designer hides "Housing" and "Seating", **Then** only
   the O-Ring mesh is shown; **When** they show them again, **Then** all three are shown.
3. **Given** the mesh view, **When** the designer selects a part in the part list, **Then** it
   is highlighted in the view; **When** they select a part in the view, **Then** it is
   selected in the list.

---

### User Story 3 - Keep the mesh in step with the setup (Priority: P2)

After generating a mesh, the designer changes the setup. If the change affects the mesh, for
example a smaller maximum mesh size for the O-ring, the mesh is marked "out of date" with the
reason, and the designer can generate a new one. Changes that do not affect the mesh, such as
a different friction value, leave it as it is.

**Why this priority**: A simulation on a mesh that no longer matches the setup would give
results the designer cannot trust, and they cannot tell by looking. The mesh only has value
once stories 1 and 2 exist.

**Independent Test**: With the reference mesh finished, change the friction of a contact and
check that the mesh is still current; then change the O-Ring's maximum mesh size and check
that the mesh is shown as out of date, names that part, and can be generated again.

**Acceptance Scenarios**:

1. **Given** a finished mesh, **When** the owner changes the O-Ring's maximum mesh size from
   0.1 mm to 0.08 mm, **Then** the mesh is shown as "out of date", the reason names the O-Ring
   and its mesh size, and the old mesh can still be viewed.
2. **Given** a finished mesh, **When** the owner changes a coefficient of friction, a material
   assignment, the size of the movement or a part's name, **Then** the mesh stays current;
   a renamed part is shown with its new name in the statistics and the view.
3. **Given** a finished mesh, **When** a new geometry for the setup becomes ready, **Then** the
   old mesh is removed and the setup has no mesh.
4. **Given** a mesh that is out of date, **When** the owner generates the mesh again and it
   finishes, **Then** the new mesh replaces the old one and is current.
5. **Given** a finished mesh, **When** the owner deletes the mesh, **Then** the setup has no
   mesh, also after a reload.
6. **Given** a setup with a finished mesh, **When** a user duplicates the setup, **Then** the
   copy has no mesh and the original keeps its mesh.

---

### User Story 4 - Understand and fix a failed mesh generation (Priority: P2)

Mesh generation can fail: a part may be too thin for its maximum mesh size, the sizes may ask
for more elements than the platform can handle, or the generation may take too long. The
designer sees in plain words which part caused the failure and what to change.

**Why this priority**: The designer is not a meshing expert. Without a readable reason that
names the part and the input to change, a failure is a dead end.

**Independent Test**: Set a maximum mesh size so small that the estimated mesh is larger than
the configured limit, start the generation, and check that it is refused before it starts
with a message naming the part and suggesting a larger size.

**Acceptance Scenarios**:

1. **Given** a ready setup whose mesh sizes would give more elements than the configured
   limit, **When** the owner starts the generation, **Then** it is refused before it starts,
   with a message naming the parts with the most elements, the estimated number and the
   limit.
2. **Given** a setup without a mesh and a generation in which meshing one part fails,
   **When** the failure is reported, **Then** the mesh state shows "failed" with an error
   naming that part and saying what to change.
3. **Given** a setup with a ready mesh and a new generation that has not finished after the
   time limit, **When** the limit passes, **Then** the previous mesh is still "ready", a
   neutral note says that the new generation did not finish in time, and the owner can
   start it again.
4. **Given** a failed generation, **When** the owner dismisses the failure, **Then** it is no
   longer shown, also after a reload, and the setup's mesh, if any, is unchanged.

---

### Edge Cases

- The setup becomes "not ready" after the mesh was generated (for example a material is
  removed): the mesh is kept and its state does not change, because readiness and mesh are
  separate. Only the inputs of REQ-ME-050 make a mesh out of date.
- A mesh size is changed while the mesh is being generated: the generation finishes with the
  inputs it started with, and the new mesh is shown as "out of date" at once.
- A new geometry is uploaded while the mesh is being generated: when the new geometry becomes
  ready, the generation's result is discarded and the setup has no mesh.
- The setup is deleted while its mesh is being generated: the setup is deleted at once and no
  part of the mesh is left behind, also when the generation finishes later.
- No worker is running: the mesh state stays "generating", the page stays usable, and after
  the time limit the generation counts as failed; a setup is never stuck in "generating".
- Meshing produces elements with a poor but valid shape: the mesh is "ready" and the
  statistics show a warning naming the parts with poorly shaped elements.
- Meshing produces an inverted or flat element: the generation fails; an invalid mesh is never
  stored.
- The owner deletes the mesh or dismisses a failure while a generation is in progress: this is
  refused with a message to wait until the generation has finished.
- Two requests to generate the mesh of the same setup arrive at the same moment: one is
  accepted and the other is refused as "already generating".
- The owner transfers the setup (spec 006) while its mesh is being generated: the generation
  finishes, and from then on only the new owner may delete or regenerate the mesh.
- One part of a setup is not a solid of revolution, or the parts revolve about different
  axes: the start is refused with a readable reason (REQ-ME-013). v1 does not mesh that
  setup.
- All parts are solids of revolution, but a movement or force is more than 1° off the
  axis: the start is refused with a readable reason (REQ-ME-013). If an existing mesh was
  made while every load was within 1° of the axis, that direction change marks the mesh
  out of date.
- After import take-over, or for a geometry imported before revolution analysis was
  stored, the analysis runs as job `geometry_revolution_analysis`, registered in
  `simulation_setup`. Until it is stored, mesh start is refused with a reason that the
  geometry analysis is not ready (REQ-ME-016). Only one analysis job runs per geometry.
  If that job dies or times out, the analysis is treated as failed with a readable
  reason. If analysis fails, the import stays ready, the failure reason is stored, and
  the next mesh start shows that reason, submits the analysis job again if none is
  active, and does not say "not a body of revolution". An empty section cut is a failed
  analysis.
- Meshing finishes with more elements than the configured limit: the generation fails, the
  mesh is not stored, and the reason names the actual count and the limit (REQ-ME-012).
- A part's half-plane section touches the revolution axis: the generation is refused with a
  readable reason naming that part (REQ-ME-015).
- The surface of the mesh has more elements than the view limit: the statistics are still
  shown, and the view says that it is not available for a mesh of this size (REQ-ME-044).

## Requirements *(mandatory)*

Requirements use EARS notation. REQ-IDs have the form `REQ-ME-NNN` (ME = Mesh) and MUST be
referenced by commits, tests and pull requests (Principle I).

### Functional Requirements

**Generating a mesh**

- **REQ-ME-001**: While a setup is reported as "ready" (REQ-SI-081), the system shall let the
  owner of the setup start the generation of its mesh.
- **REQ-ME-002**: If a user starts the mesh generation of a setup that is not "ready", then the
  system shall refuse it with a message that the setup must be ready first, and shall start
  nothing.
- **REQ-ME-003**: When the owner starts a mesh generation, the system shall confirm the start
  within 2 seconds, show the setup's mesh state as "generating", and generate the mesh in the
  background, outside the handling of the request. The start shall use only values already
  stored for the setup and its geometry, and shall not parse CAD files.
- **REQ-ME-004**: If a user starts the mesh generation of a setup whose mesh state is
  "generating", then the system shall refuse it with a message that a mesh is already being
  generated.
- **REQ-ME-005**: When a mesh is generated, the system shall mesh every part of the setup with
  elements whose size honours the part's maximum mesh size: no element edge in the
  cross-section shall be longer than 1.25 times that size. If an edge is longer after the
  sizing rule in the plan, the generation shall fail as in REQ-ME-020. The sector is one
  element thick around the axis.
- **REQ-ME-013**: Where every part of a setup is a solid of revolution about one common
  axis and every prescribed movement and force is along that axis, the system shall
  mesh a sector of each part of the configured angle (default 3°, at most 10°), one
  element thick around the axis, by revolving the part's section into hexahedra, and shall
  record the axis, the sector angle and the nodes on each of the two cut planes. A
  movement or force is along the axis when the angle between its direction and the axis,
  or the opposite of the axis, is at most 1°. If any part is not a solid of
  revolution about one common axis, or a prescribed movement or force is not along
  that axis, the system shall refuse to start with a readable reason and shall start
  nothing. The system shall not mesh a part with free tetrahedra, a 180° half, or a 360°
  ring.
- **REQ-ME-014**: The system shall show that a mesh is a sector and its angle.
- **REQ-ME-015**: If a part's section touches the revolution axis, then the system shall
  refuse the start with a readable reason that names the part, because revolving that
  section would collapse elements at the axis.
- **REQ-ME-016**: After a geometry import has succeeded and the setup has taken over that
  geometry, the system shall analyse the geometry in job `geometry_revolution_analysis`,
  registered by `simulation_setup`, and store, for each solid, whether it is a solid of
  revolution about a detected common axis, that axis, the area of its half-plane section,
  and whether that section touches the axis. The check shall use points sampled on the CAD
  surfaces and the 0.05 mm tolerance of the plan, plus the revolved-volume comparison of
  the plan. The import itself shall not run this analysis. If analysis fails, the import
  shall stay successful and the system shall store a readable analysis-failure reason. An
  empty half-plane section cut is a failed analysis, not a finding that the part is not a
  body of revolution. A solid that already fails the rotation check is stored as not a
  body of revolution; the section is cut only for solids that pass that check. The
  half-plane shall be large enough to cut every solid of the model. The system shall
  store the analysis job id and shall keep at most one active analysis job per geometry.
  A queued analysis job that waits longer than the geometry import wait limit is treated
  as failed. If that job is gone, failed, or past its time limit while analysis is still
  missing, the system shall treat the analysis as failed and store a readable reason. Until analysis is stored, mesh start shall refuse with a
  readable reason that the geometry analysis is not ready. If a stored analysis-failure
  reason is present, mesh start shall show that reason and shall submit
  `geometry_revolution_analysis` again if no analysis job is already active. The setup
  response shall include the analysis state (`pending`, `ready`, or `failed`). Reading a
  setup shall return the stored mesh and analysis state without locking or writing.
  Recording a dead mesh or analysis job as failed happens on mesh endpoints and when a
  worker starts. The system shall not report a missing or failed analysis as "not a body
  of revolution".
- **REQ-ME-006**: When a mesh is generated, the system shall mesh each part that is "held
  stiff" (REQ-SI-057) as a solid, in the same way as every other part.
- **REQ-ME-007**: The mesh of each part shall have a total element volume within 1 % of the
  matching sector of the part. Every node of the meshed section outline shall lie on that
  outline within 0.001 mm. Whether a part is a solid of revolution is decided with the
  0.05 mm tolerance of the stored analysis on the CAD solid, and with the revolved-volume
  check of the plan (REQ-ME-016), not with the 0.001 mm node rule and not from a
  triangulation.
- **REQ-ME-008**: The system shall mesh each part separately; nodes shall not be shared
  between parts.
- **REQ-ME-009**: When a mesh generation succeeds, the system shall store the mesh, show the
  setup's mesh state as "ready", and record the inputs it was generated from (REQ-ME-050).
- **REQ-ME-010**: The system shall keep at most one mesh per setup. When a generation
  succeeds, its mesh shall replace the previous one; until then the previous mesh shall stay
  available.
- **REQ-ME-011**: When the same setup inputs are meshed again, the system shall produce the
  same numbers of elements and nodes for every part.
- **REQ-ME-012**: Before starting a generation, the system shall estimate the number of
  elements of each part from its stored section area and maximum mesh size, for one layer
  around the axis. If the total is larger than the configured limit, then the system shall
  refuse to start, and the message shall name the parts with the most elements, the
  estimated total and the limit, and suggest larger mesh sizes. After meshing, if the
  actual total number of elements is larger than the configured limit, the system shall
  fail the generation as in REQ-ME-020 and shall not store the mesh. The default limit is
  set in the plan so that the reference case is allowed and the solver's equation budget
  on the staging VM is respected.

**Failures**

- **REQ-ME-020**: If meshing a part fails, then the system shall fail the generation with a
  readable reason that names the part and says what to change (for example a smaller maximum
  mesh size for a thin part), and shall show it as in REQ-ME-027.
- **REQ-ME-027**: When a generation fails, the system shall keep the previous mesh, if any,
  with its state ("ready" or "out of date"), and shall show the failure's reason as a
  neutral note next to it. While the setup has no previous mesh, the system shall show the
  mesh state as "failed" and the reason as an error. The failure shall be shown until the
  owner dismisses it or a new generation starts.
- **REQ-ME-021**: If a generated mesh contains an element with zero or negative volume, then
  the system shall fail the generation as in REQ-ME-020 and shall not store the mesh.
- **REQ-ME-022**: If a mesh generation has not finished within the configured time limit
  after it was started (default 30 minutes), whether or not the work has begun, then the
  system shall fail the generation with the reason that it did not finish in time, show it
  as in REQ-ME-027, and let the owner start it again.
- **REQ-ME-023**: If a mesh generation fails for an internal reason, then the system shall
  show a readable reason that does not expose internal details, and shall record the details
  in the platform's log.
- **REQ-ME-024**: When the owner dismisses a failed generation, the system shall stop showing
  the failure, also after a reload, and shall leave the setup's mesh unchanged.
- **REQ-ME-025**: If a user deletes the mesh or dismisses a failure of a setup whose mesh
  state is "generating", then the system shall refuse it with a message to wait until the
  generation has finished.
- **REQ-ME-026**: If the system refuses a request of this feature, then it shall answer in
  the platform's standard error structure with a readable reason.

**Statistics**

- **REQ-ME-030**: While a setup has a mesh, the system shall show the total numbers of
  elements and nodes, the time it took to generate and when it was generated, and for each
  part the element count, node count, element types, the maximum mesh size used and a
  quality summary.
- **REQ-ME-031**: The quality summary of a part shall give the smallest and the mean value of
  a documented element shape measure that ranges from 0 to 1, where 1 is an ideal shape, and
  the number of elements below the configured quality threshold.
- **REQ-ME-032**: If a part has elements below the quality threshold, then the system shall
  show a warning naming that part, and this warning alone shall not make the generation fail.

**Mesh view**

- **REQ-ME-040**: While a setup has a mesh, the system shall show a 3D view of it with the
  element edges on the surface of every part, which the user can rotate, move and zoom, and
  which shows the directions of the x, y and z axes.
- **REQ-ME-041**: When a user selects a part in the part list, the system shall highlight
  that part in the mesh view; when a user selects a part in the mesh view, the system shall
  select it in the part list.
- **REQ-ME-042**: The system shall let the user hide and show each part in the mesh view.
- **REQ-ME-043**: While the mesh is "out of date", the mesh view shall say so.
- **REQ-ME-044**: If the surface of a mesh has more elements than the configured view limit,
  then the system shall not show the mesh view, shall still show the statistics, and shall
  say that the view is not available for a mesh of this size.

**Keeping the mesh in step with the setup**

- **REQ-ME-050**: The inputs a mesh is generated from are: the setup's geometry, its set of
  parts, each part's maximum mesh size, the configured sector angle, and whether every
  prescribed movement and force is along the common axis within 1° (REQ-ME-013).
- **REQ-ME-051**: When an input of REQ-ME-050 changes after a mesh was generated from it, the
  system shall show the mesh as "out of date" with the reason, naming each changed part and
  input, shall keep showing its statistics and view, and shall let the owner generate it
  again.
- **REQ-ME-052**: When any other input of a setup changes (material assignments, contacts,
  fixations, the size of a movement or force, a direction change that keeps every load
  along the axis within 1°, part names), the system shall keep the mesh state unchanged
  and show current part names with the mesh.
- **REQ-ME-053**: When a new geometry of a setup becomes ready (REQ-SI-018), the system shall
  delete the setup's mesh and discard the result of any generation in progress.
- **REQ-ME-054**: When a setup is deleted, the system shall delete its mesh, including when a
  generation is in progress, and shall keep no part of that mesh when the generation finishes
  afterwards.
- **REQ-ME-055**: The system shall let the owner delete the mesh of a setup.
- **REQ-ME-056**: When a setup is duplicated (REQ-SI-006), the system shall not copy its mesh;
  the copy starts without a mesh.
- **REQ-ME-057**: If an input of REQ-ME-050 changes while a mesh is being generated, then the
  system shall generate the mesh from the inputs recorded when the generation started, and
  shall record those start inputs, so that the finished mesh is shown as "out of date" at
  once.
- **REQ-ME-058**: If two requests of this feature for the same setup, or such a request and a
  change of the setup, arrive at the same time, then the system shall apply them one after the
  other, as in REQ-SI-096.

**Access, interface and logging**

- **REQ-ME-060**: The system shall let only the owner of a setup start a mesh generation,
  delete the mesh and dismiss a failed generation, and shall refuse every other user as in
  REQ-OW-021 and REQ-OW-024. Every signed-in user may see the mesh state, statistics and view
  of every setup (REQ-OW-010). (Amended by spec 011, REQ-GR-091: the members of a group the
  setup is shared with may do the same as its owner.)
- **REQ-ME-061**: Every operation of this feature that changes a setup's mesh shall be covered
  by the ownership check of REQ-OW-060.
- **REQ-ME-062**: The system shall offer every operation of this feature (start, state,
  statistics, mesh view data, delete, dismiss) through the documented programming interface,
  and each shall appear in the machine-readable API description; the screens shall use only
  that interface.
- **REQ-ME-063**: The input screens shall offer the mesh generation, mesh state, statistics
  and mesh view in the existing mesh size step (REQ-SI-093). They shall offer to start the
  generation only to the owner and only while the setup is "ready", and otherwise say why
  not, with a link to the readiness summary.
- **REQ-ME-064**: While a mesh is "generating", or while geometry analysis is pending, the
  input screens shall show that state and, for meshing, the time since the generation was
  started, and shall update the state without a reload when it changes.
- **REQ-ME-065**: The screens of this feature shall follow the accessibility and theme
  behaviour of spec 002, including operation by keyboard for everything except free rotation
  of the mesh view, for which the part list is the keyboard alternative.
- **REQ-ME-066**: When a mesh generation is started, succeeds, fails or is refused, and when a
  mesh is deleted, the system shall write one structured log event naming the setup, the
  acting account (REQ-OW-053), and, where known, the element and node counts, the duration
  and the reason. The events shall contain no geometry or mesh content.
- **REQ-ME-067**: The time limit of REQ-ME-022, the element limit of REQ-ME-012, the
  quality threshold of REQ-ME-031, the view limit of REQ-ME-044 and the sector angle of
  REQ-ME-013 shall be configurable by the operator of the platform, each as one setting for
  the whole platform. Designers shall not be able to change them.

### Key Entities

- **Mesh**: The finite-element mesh of one setup. Has a state (`generating`, `ready`,
  `out of date`, or `failed` while a failed generation left no previous mesh; none while the
  setup has no mesh), the time it was generated and
  how long it took, the recorded inputs it was generated from (REQ-ME-050), and one part mesh
  for each part. At most one per setup.
- **Part mesh**: The mesh of one part. Has its nodes and elements, element types, the maximum
  mesh size used, and statistics (element count, node count, quality summary). Shares no
  nodes with other part meshes. The mesh also records the axis, the sector angle, and the
  nodes on each of the two cut planes (REQ-ME-013).
- **Geometry analysis**: Stored after import take-over for the setup's current geometry.
  Has a state (`pending`, `ready`, or `failed`), one analysis job id, and a readable
  reason when the state is `failed` (REQ-ME-016).
- **Mesh generation**: One attempt to generate the mesh of a setup. Has a start time, a state
  and, when failed, a readable reason naming the part if one is concerned, and whether the
  owner has dismissed it. A failed attempt leaves the previous mesh in place.
- **Quality summary**: Smallest and mean element shape value of a part (0 to 1) and the
  number of elements below the quality threshold. Derived from the part mesh.

### Reference Case

The spec 003 reference case (the project partner's O-ring seal example) is the reference case for
this feature's acceptance tests (Principle II), entered as in spec 003 with maximum mesh
sizes Seating 1.0 mm, Housing 0.4 mm, O-Ring 0.1 mm.

Expected outcome for this feature:

- After import, the stored analysis recognises all three parts as solids of revolution
  about the y axis (REQ-ME-013, REQ-ME-016). The mesh generation finishes with state
  "ready" for both friction variants, and the mesh is shown as a 3° sector, because the
  prescribed movement is along that axis (REQ-ME-013, REQ-ME-014). Housing and Seating
  are meshed as solids by the same section-then-revolve path (REQ-ME-006).
- Every part has a mesh in which no edge within the cross-section is longer than 1.25 times
  its maximum mesh size (REQ-ME-005), with no element of zero or negative volume
  (REQ-ME-021).
- Each part's mesh volume is within 1 % of the matching 3° sector of the part, and its
  section-outline nodes lie on that outline within 0.001 mm (REQ-ME-007).
- Meshing the setup twice gives the same element and node counts (REQ-ME-011).

Whether the mesh is fine enough for accurate results (for example a mesh study of the
mounting force) belongs to the simulation feature.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On the staging VM (2 vCPU, 8 GB, spec 005) with a free worker, the reference
  case mesh is "ready" within 2 minutes of the generation being started.
- **SC-002**: A mesh generation start is confirmed within 2 seconds in 100% of the acceptance
  tests.
- **SC-003**: 100% of the failure cases in the acceptance tests (part that cannot be meshed,
  part that is not a body of revolution, section that touches the axis, sideways load,
  geometry analysis not ready, geometry analysis failed, element limit exceeded at start
  or after meshing, time limit exceeded, internal error) end in a refused request or a
  failed generation shown with a readable reason (REQ-ME-027); none leaves a setup in
  "generating" after the time limit.
- **SC-004**: In 100% of the acceptance tests, a change to an input of REQ-ME-050 shows the
  mesh as "out of date" at the next view of the setup, and a change to any other input does
  not.
- **SC-005**: The reference case mesh view appears within 10 seconds of opening it on a
  typical office laptop, and selecting a part highlights it in under 1 second.
- **SC-006**: Starting from the ready reference case, a designer who has never used the mesh
  step starts the generation and finds the element count and quality of the O-Ring without
  help in under 2 minutes, not counting the generation time.
- **SC-007**: Every operation of this feature can be carried out without the screens, using
  only the documented interface, and 100% of its operations appear in the API description.

## Assumptions

- **The meshing method is decided in spike 2 (#42, ADR-013, ADR-014).** This spec names no
  library. The plan uses Netgen section meshing revolved to hex8 (ADR-013) and the 3° sector
  for bodies of revolution (ADR-014 / REQ-ME-013). Choosing element types that suit nearly
  incompressible rubber is part of that decision; this spec only requires that the types are
  shown (REQ-ME-030). How held-stiff parts are represented in the stored mesh versus ADR-014's
  rigid steel outlines is settled in the plan without changing REQ-ME-006's acceptance.
- **Edge-length tolerance.** Meshers treat a maximum size as a target and may exceed it
  slightly; "honours the maximum mesh size" is therefore defined as no edge longer than
  1.25 times that size (REQ-ME-005). The plan states the sizing and retry rule that makes
  this hold for the reference sections.
- **The quality measure** is a standard element shape measure from 0 to 1, named and
  documented in the plan; the default threshold (REQ-ME-031), the default element limit
  (REQ-ME-012) and the default view limit (REQ-ME-044) are set in the plan. The element
  limit is set from what the current solver can handle on the staging VM.
- **Readiness is unchanged.** The readiness check of spec 003 does not look at the mesh. The
  later simulation feature decides whether it needs a current mesh in addition to "ready".
- **Parts share no nodes** (REQ-ME-008). The parts of the reference case touch only through
  contacts, which the simulation feature defines from the setup's contacts.
- **Duplicating a setup does not copy its mesh** (REQ-ME-056), so that REQ-SI-006 of spec 003
  stays unchanged. Regenerating is cheap for the reference case.
- **The mesh lives in the existing mesh size step** (REQ-ME-063), so that the step order of
  REQ-SI-093 and the readiness actions of REQ-SI-101 and REQ-SI-102 stay unchanged. The 3D
  preview of spec 003 for identifying parts is unchanged; the mesh view is a separate view.
- **No mesh history.** Only the current mesh is kept; earlier meshes are not listed.
- **Sector meshes** (clarified 2026-12-09, updated 2026-12-22). ADR-013 measured linear
  tetrahedra as locking (+75 % / +79 %) and ADR-014 keeps a free full-3D tet mesh out of
  reach for staging. A 3° sector one element thick is the only v1 mesh. The default element
  limit is 3,000 elements. ADR-015 says Skyline becomes slow above roughly 20,000
  equations; that figure is equations, not elements. At about 6 equations per hex8,
  3,000 elements is about 18,000 equations. A one-layer sector of the reference case is
  about 2,007 elements after the edge-check retry. The configured sector angle is at most
  10°, so the one-layer volume loss stays within REQ-ME-007. A load is along the axis
  within 1°. Applying symmetry conditions on the cut
  planes and scaling forces belong to the simulation feature; this feature only records
  what it needs (REQ-ME-013).
- **Axis detection in v1** uses the three global axes through the bounding-box centre
  (plan / research R4), with a 0.05 mm tolerance on points sampled on the CAD surfaces,
  plus a 1 % revolved-volume check (#100, #117). An assembly whose axis is not global, or
  whose parts sit off that centre, is not treated as a body of revolution and is refused.
- **Spec 006 is not changed by this spec. Spec 003 is not changed by this spec either**:
  spec 010 already amended its out-of-scope note so that the mesh (spec 009) uses a sector
  model for bodies of revolution about one common axis. No requirement of spec 003 changes.
  Spec 010 still describes a full 3D tetrahedral mesh that spec 009 no longer produces;
  that follow-up belongs to spec 010 before that feature is implemented.
- **Out of scope**: running FEBio, writing solver input files, results, contact definition,
  symmetry conditions on the cut planes, meshing a part that is not a solid of revolution
  (including free tetrahedra and tet10), 180° and 360° hexahedral models, meshing a setup
  whose loads are not along the axis, wedge elements on the axis, detecting a revolution
  axis that is not a global x, y or z axis or that does not pass through the bounding-box
  centre (those setups are refused in v1),
  direction-dependent mesh sizes, local refinement on faces or edges, editing a mesh by hand,
  importing or exporting meshes, cancelling a running generation, and AI assistance.
- **Dependencies**: spec 003 (setups, parts, mesh sizes, readiness, the processing pattern of
  the geometry import), spec 006 (ownership), spec 001 (job queue, error structure, API
  description), spec 002 (app shell, accessibility), spec 005 (staging VM for SC-001), and
  ADR-013 from #42 (mesher and idealisation).
