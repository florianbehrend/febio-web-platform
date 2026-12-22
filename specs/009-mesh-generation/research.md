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
revolution analysis), `jobs`, and `identity` — already allowed directions. Revolution
analysis itself runs in the geometry import job, because that job may parse CAD.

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
geometry import, detect solids of revolution with the spike approach: test the three
**global** axes through the bounding-box **centre**, tolerance **0.01 mm** (sewing
tolerance of spec 003 R2). The check must not depend on which surface points a
triangulation yields (#100, #117 measured 0.024 mm on one copy of the reference file).
Store per solid: revolution flag, axis, section area, and whether the section touches the
axis (REQ-ME-016). A 3° sector is used only if **all** parts pass and **every** prescribed
movement and force is parallel to that axis; fixations do not affect the choice. A sideways
load is **refused** in v1. 180° / 360° revolve is out of scope. Record axis, angle, and
cut-plane node sets with the mesh (REQ-ME-013, REQ-ME-014). The start request reads stored
analysis only.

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
is missing, start is refused as analysis-not-ready and a background analysis runs; it does
not report "not a body of revolution" (REQ-ME-016).

## R10. Operator defaults (REQ-ME-067)

| Setting | Default | Basis |
|---------|---------|--------|
| `MESH_SECTOR_ANGLE_DEG` | `3` | ADR-014 / spike |
| `MESH_GENERATION_MAX_WAIT_SECONDS` | `1800` | Spec default 30 min |
| `MESH_GENERATION_MAX_RUNTIME_SECONDS` | `1200` | < wait; SC-001 target ≪ this |
| `MESH_ELEMENT_LIMIT` | `5000` | Element count, not equations. ADR-015: Skyline becomes slow above roughly 20,000 **equations**. The estimate is stored section area / size² × one layer (REQ-ME-012). The O-ring sector is 252 hex8; the three-part reference sector is well below 5,000. A volume/size³ estimate would give about 91,000 for the O-ring alone and must not be used. |
| `MESH_QUALITY_THRESHOLD` | `0.3` | R7 |
| `MESH_VIEW_SURFACE_ELEMENT_LIMIT` | `250000` | Reference sector well below; protects browser (REQ-ME-044) |

**Estimate (REQ-ME-012).** For each part, `ceil(section_area_mm2 / max_mesh_size_mm²)`.
That under-counts the spike O-ring (about 177 against 252), so the start check uses
`ceil(1.5 × section_area / size²)` so a slightly denser mesh is not refused up front and
the start is still refused when sizes ask for far more elements than the limit.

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
