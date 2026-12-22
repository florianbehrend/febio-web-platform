# Research: Mesh Generation

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Date**: 2026-12-18

Resolves every open technical question for the plan. Spike evidence:
`spikes/042-mesher-idealisation/`, [ADR-013](../../docs/adr/ADR-013-mesher.md),
[ADR-014](../../docs/adr/ADR-014-idealisation-and-model-generation.md).

## R1. Where meshing lives

**Decision**: Implement mesh generation inside `simulation_setup` (new internal packages and
public functions). Register job type `mesh_generation` next to `geometry_import`. Do **not**
add a new feature module for v1.

**Rationale**: The mesh belongs to one setup; readiness, ownership locks and the Mesh step
already live here. Cross-module use is only `geometry` (shapes / BREP / body ids / stored
revolution analysis), `jobs`, and `identity` — already allowed directions. `geometry`
imports no other feature module, so it does not import `jobs`. `simulation_setup`
registers `geometry_import` and also `geometry_revolution_analysis`; both handlers call
public functions of `geometry`. Those functions may parse CAD.

**Alternatives considered**:

| Option | Why not |
|---|---|
| New `meshing` module | Extra boundary and router ownership for data that is 1:1 with `setup` |
| Put Netgen in `geometry` | Geometry is CAD import/preview; meshing is a setup action with different lifecycle |

## R2. Mesher and element types (ADR-013)

**Decision**: Pin `netgen-mesher` to the exact version validated in spike 2. For every
mesh this feature stores: Netgen triangles of the part section, each triangle split into
three quads, then revolve the sector angle into **one layer** of **hex8**. Start at **twice**
the part's `max_mesh_size_mm`. After the split, move boundary midpoints onto the section
outline (as spike 042 does). If any section edge is longer than 1.25× the size, retry with a
smaller triangle size (2.0, 1.5, 1.25, 1.0, 0.75, 0.5 times the requested size) until the
check holds; otherwise fail (REQ-ME-005). Reject a result that is not all-hex. Import
Netgen only in `simulation_setup/internal/mesher.py`; add an import-linter forbidden
contract like OCP. Free tetrahedra are not produced.

**Rationale**: ADR-013 measurements: hex8 within ~3 % of the partner force reference; tet4
locks; licence LGPL-2.1 (commercial use OK). Spike meshing time ≪ 1 s for the seal section.

**Alternatives considered**: Gmsh (GPL — rejected in ADR-013); own O-grid (circle-only);
FEBio Studio meshers (not headless / wrong licences).

## R3. Held-stiff parts vs ADR-014 rigid steel

**Decision**: This feature meshes **every** part as a solid, including parts that are
"held stiff" (REQ-ME-006), with the same section→revolve hex path as the seal, honouring
each part's `max_mesh_size_mm`. ADR-014's rigid shell outlines for steel are **out of
scope** here. Spike 042's sections show that neither Housing nor Seating of the reference
case touches the axis. A task still meshes those two parts as solids before REQ-ME-006 is
treated as met. If a section **touches the axis**, revolving collapses elements at r = 0:
v1 **refuses** with a readable reason (REQ-ME-015) and does not insert wedge elements.

**Rationale**: The spec keeps the mesh independent of boundary conditions. Axis collapse
would fail REQ-ME-021, so a readable refusal is required.

**Alternatives considered**: Skip meshing steel — would violate REQ-ME-006. Wedge elements
at the axis — deferred past v1.

## R4. Sector choice and angle (ADR-014 / REQ-ME-013)

**Decision**: Default sector angle **3°** (`MESH_SECTOR_ANGLE_DEG`, REQ-ME-067). During
geometry import, detect solids of revolution as follows. Test the three **global** axes
through the bounding-box **centre**. Sample points **on the CAD surfaces** (curve/surface
evaluation, not a triangulation). Rotate each sample about the candidate axis by the same
three angles as the spike and measure the distance back to the surface. A solid is a body
of revolution only if the largest distance is at most **0.05 mm**. The review of 67d9fd0
measured the reference file's third solid at 0.024 mm (60 surface points) and 0.031 mm
(245 surface points), so 0.01 mm and 0.03 mm both refuse the reference. Add the second
check from ADR-014 / #100: each solid's volume must match `2π ×` section-centroid radius
`×` section area within **1 %**. That 1 % covers the 0.2 % by which a seating section area
varied with angle. The revolved-volume check uses the cut at 0°. If a half-plane cut
returns no face, that is a **failed analysis**, not "not a body of revolution": on one
reference part the cut works at 0° and returned no face at 0.65 and 1.57 rad in the
review of a3ef505. Store per solid: revolution flag, axis, section area, whether the
section touches the axis, and any analysis-failure reason (REQ-ME-016). A 3° sector is
used only if **all** parts pass and **every** prescribed movement and force is parallel to
that axis; fixations do not affect the choice. A sideways load is **refused** in v1.
180° / 360° revolve is out of scope. Record axis, angle, and cut-plane node sets with the
mesh (REQ-ME-013, REQ-ME-014). The start request reads stored analysis only.

The review of a3ef505 ran this check on both spike 042 models: surface deviation 0.034 mm
and 0 mm against 0.05 mm; revolved-volume difference 0.18 % and 0 % against 1 %.

**Import and older geometries.** `process_geometry` calls the public geometry analysis
function after the solids are stored. If that analysis fails, the import still succeeds
and `analysis_failure_detail` is stored. `simulation_setup` registers job
`geometry_revolution_analysis`; its handler calls the same public geometry function.
If a ready geometry has null analysis, mesh start submits that job (`geometry_id`) and
refuses as analysis-not-ready. If `analysis_failure_detail` is set, mesh start shows that
reason, submits the same job again, and does not say "not a body of revolution". The
worker, through `simulation_setup`, also submits the job for ready geometries with null
analysis when it starts.

**v1 limitation**: an assembly whose revolution axis is not a global x/y/z axis, or whose
solids sit off the bounding-box centre, is **not** recognised as a body of revolution and
is **refused**. That is in the spec's out-of-scope list.

**Rationale**: Spike and ADR-014; matches the spec clarifications of 2026-12-09 and
2026-12-22. Spec 010 already treats half and full hexahedral models as out of scope.

## R5. Edge-length factor 1.25 (REQ-ME-005)

**Decision**: Keep **1.25×** `max_mesh_size_mm` as the hard acceptance check on
section-plane edges. A longer section edge **fails** the generation after the retry rule in
R2 (REQ-ME-005, REQ-ME-020). Starting at 2× without retry is not enough: the review of
6df7f70 measured the spike O-ring section at 1.31× with 42 of 528 edges over 1.25×. The
plan therefore requires the retry, not a looser factor.

**Rationale**: Spec assumption; meshers overshoot slightly. REQ-ME-005 stays a hard
failure; the mesher must refine until the factor holds.

## R6. Sector only; no free tetrahedra

**Decision**: v1 never meshes a solid with free tetrahedra, a 180° half, or a 360° ring.
tet4 locks (ADR-013: +75 % / +79 %). tet10 is not used (ADR-013). Spec 010 puts half and
full hexahedral models out of scope. Mesh the 3° sector only. Refuse a non-revolution part
and a sideways load (REQ-ME-013). Always validate no zero/negative volume elements
(REQ-ME-021). Project section boundary midpoints onto the outline before revolving, so
REQ-ME-007 can hold (spike 042).

**Rationale**: ADR-014 step 3 is out of scope for spec 010; a free full-3D tet mesh is out
of reach for staging.

## R7. Quality measure (REQ-ME-031)

**Decision**: Documented measure = **scaled Jacobian** mapped to \[0, 1\] for hex/quad
(1 = ideal), as used in the spike notes. Default quality threshold **0.3**
(`MESH_QUALITY_THRESHOLD`): warn only (REQ-ME-032), do not fail.

**Rationale**: Same metric as spike tables; threshold below spike worst hex (~0.65) so
normal Netgen trisplit meshes do not warn spuriously, but inverted/near-flat still fail via
REQ-ME-021.

## R8. Process / packaging (Netgen + OCP)

**Decision**: Call Netgen **in-process** in the worker (no `subprocess` — only
`solver_adapter` may spawn). Pass shapes as BREP files on `STORAGE_DIR` if needed.
Packaging follows #99 / #128: **PyPI wheel on Linux x86-64**; **source build of the same
6.2.2608 on Linux arm64** in a Dockerfile stage chosen by `TARGETARCH`. The dependency
uses a platform marker `sys_platform != "linux" or platform_machine != "aarch64"` so
`uv sync` on arm64 does not fail looking for a missing wheel. An emulated amd64 container
on Apple silicon is **not** a supported path (`import netgen` hangs). #128 ran the x86-64
wheel next to `cadquery-ocp` in one process on a GitHub-hosted runner; a separate mesh
worker image is not required for that clash.

**Rationale**: Constitution / AGENTS.md process rule; spike #99 / PR #128.

## R9. Job, progress, failure UX

**Decision**: Mirror geometry import: `POST` starts job → 202 + mesh state `generating`;
poll via `GET setup` (or dedicated mesh resource embedded in setup detail); on failure keep
previous mesh and show dismissible note (REQ-ME-027 / REQ-SI-104 pattern). Time limit
default **1800 s** wait from start (`MESH_GENERATION_MAX_WAIT_SECONDS`); runtime cap on the
job type ≤ that. Late results after delete/geometry replace are discarded like import.

**Rationale**: Spec explicitly asks for the same reporting pattern as geometry import.
Start uses stored revolution analysis (R4) and the section-area estimate (R10). If analysis
is missing, start submits `geometry_revolution_analysis` and is refused as
analysis-not-ready. If analysis failed, start shows the stored analysis-failure reason
and submits that job again. It does not report either case as "not a body of revolution"
(REQ-ME-016). After meshing, the handler fails the generation if the actual element count
exceeds `MESH_ELEMENT_LIMIT`.

## R10. Operator defaults (REQ-ME-067)

| Setting | Default | Basis |
|---------|---------|--------|
| `MESH_SECTOR_ANGLE_DEG` | `3` | ADR-014 / spike |
| `MESH_GENERATION_MAX_WAIT_SECONDS` | `1800` | Spec default 30 min |
| `MESH_GENERATION_MAX_RUNTIME_SECONDS` | `1200` | < wait; SC-001 target ≪ this |
| `MESH_ELEMENT_LIMIT` | `3000` | Element count, not equations. ADR-015: Skyline becomes slow above roughly 20,000 **equations**. At about 6 equations per hex8, 3,000 elements is about 18,000 equations. The review of 67d9fd0 measured the reference sector at 2,007 hex8 after the 1.25× retry. A volume/size³ estimate would give about 91,000 for the O-ring alone and must not be used. |
| `MESH_QUALITY_THRESHOLD` | `0.3` | R7 |
| `MESH_VIEW_SURFACE_ELEMENT_LIMIT` | `250000` | Reference sector well below; protects browser (REQ-ME-044) |

**Estimate (REQ-ME-012).** For each part, the start check uses
`ceil(1.5 × section_area_mm2 / max_mesh_size_mm²)`. The review of 67d9fd0 measured that
estimate at 391 for the reference, against 2,007 actual elements, because small features
of the steel parts force a finer mesh. A single larger multiplier cannot fix that without
refusing the reference. The start estimate is therefore only a cheap refusal for obviously
large sizes. After meshing, if the actual total exceeds `MESH_ELEMENT_LIMIT`, the
generation fails and the mesh is not stored.

**Planning numbers for T057 / T058** (review of 67d9fd0, spike mesher; the product mesher
must confirm them):

| Part | Triangle factor that passes | Longest edge / size | Elements | Start estimate |
|------|----------------------------:|--------------------:|---------:|---------------:|
| O-Ring | 1.5 | 1.08 | 438 | 266 |
| Housing | 1.5 | 1.07 | 486 | 88 |
| Seating | 1.5 | 1.06 | 1,083 | 37 |

## R11. Preview format

**Decision**: After a successful mesh, write a binary glTF of **surface edges** (line
segments) keyed by part/body id, served like the geometry preview. Reuse the three.js viewer
with an edges mode (ADR-008). If surface element count > view limit, omit the file and
return a flag (REQ-ME-044).

**Rationale**: Matches existing preview pipeline; designers need edges, not a solid render.

## R12. Determinism (REQ-ME-011)

**Decision**: Pin Netgen version; fix meshing RNG seed if the API exposes one; same BREP +
sizes → assert equal element/node counts in the reference-case test. Do not claim bit-identical
node coordinates across platforms.

**Rationale**: Spec requires same counts; ADR-013 warns version drift shifts meshes.
