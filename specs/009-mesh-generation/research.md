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
already live here. Cross-module use is only `geometry` (shapes / BREP / body ids), `jobs`,
and `identity` — already allowed directions.

**Alternatives considered**:

| Option | Why not |
|---|---|
| New `meshing` module | Extra boundary and router ownership for data that is 1:1 with `setup` |
| Put Netgen in `geometry` | Geometry is CAD import/preview; meshing is a setup action with different lifecycle |

## R2. Mesher and element types (ADR-013)

**Decision**: Pin `netgen-mesher` to the exact version validated in spike 2. For every
mesh this feature stores: Netgen triangles of the part section at **twice** the part's
`max_mesh_size_mm`, each triangle split into three quads, then revolve into **hex8** (by the
sector angle, 180°, or 360°). Reject a result that is not all-hex (Netgen silently ignores
bad parameters). Import Netgen only in `simulation_setup/internal/mesher.py`; add an
import-linter forbidden contract like OCP. Free tetrahedra are not produced.

**Rationale**: ADR-013 measurements: hex8 within ~3 % of the partner force reference; tet4
locks; licence LGPL-2.1 (commercial use OK). Spike meshing time ≪ 1 s for the seal section.

**Alternatives considered**: Gmsh (GPL — rejected in ADR-013); own O-grid (circle-only);
FEBio Studio meshers (not headless / wrong licences).

## R3. Held-stiff parts vs ADR-014 rigid steel

**Decision**: This feature meshes **every** part as a solid, including parts that are
"held stiff" (REQ-ME-006), with the same section→revolve hex path as the seal, honouring
each part's `max_mesh_size_mm`. ADR-014's rigid shell outlines for steel are **out of
scope** here. ADR-013 never meshed the steel parts; a task must mesh Housing and Seating of
the reference case this way before REQ-ME-006 is treated as met. If a section **touches the
axis**, revolving collapses elements at r = 0: v1 **refuses** with a readable reason
(REQ-ME-015) and does not insert wedge elements.

**Rationale**: The spec keeps the mesh independent of boundary conditions. Axis collapse
would fail REQ-ME-021, so a readable refusal is required.

**Alternatives considered**: Skip meshing steel — would violate REQ-ME-006. Wedge elements
at the axis — deferred past v1.

## R4. Sector choice and angle (ADR-014 / REQ-ME-013)

**Decision**: Default sector angle **3°** (`MESH_SECTOR_ANGLE_DEG`, REQ-ME-067). Detect
solids of revolution with the spike approach: sample surface points, test the three **global**
axes through the bounding-box **centre**, tolerance **0.01 mm** (sewing tolerance of spec
003 R2), plus a volume vs revolved-section check when productised (#100 can tighten later).
A 3° sector is used only if **all** parts pass and **every** prescribed movement and force
is parallel to that axis; fixations do not affect the choice. If all parts pass but a load
is sideways, revolve by **180°** when the assembly and loading share a mirror plane,
otherwise **360°** (ADR-014 step 3), still hex8. If any part is not a body of revolution
about that common axis, **refuse** the start (REQ-ME-013). Record axis, angle, and
cut-plane node sets with the mesh (REQ-ME-013, REQ-ME-014).

**v1 limitation**: an assembly whose revolution axis is not a global x/y/z axis, or whose
solids sit off the bounding-box centre, is **not** recognised as a body of revolution and
is **refused**. That is in the spec's out-of-scope list.

**Rationale**: Spike and ADR-014; matches the spec clarifications of 2026-12-09 and
2026-12-22.

## R5. Edge-length factor 1.25 (REQ-ME-005)

**Decision**: Keep **1.25×** `max_mesh_size_mm` as the hard acceptance check on
section-plane edges. A longer section edge **fails** the generation (REQ-ME-005,
REQ-ME-020). Netgen's 2× triangle size before split is an implementation detail to *target*
the requested size. Before REQ-ME-005 is promised, measure the longest section edge after
the split on the three reference parts (Housing, Seating, O-Ring).

**Rationale**: Spec assumption; meshers overshoot slightly. The spike did not record the
longest edge after the split.

## R6. No free tetrahedra; 180° / 360° revolve

**Decision**: v1 never meshes a solid with free tetrahedra. tet4 locks (ADR-013: +75 % /
+79 %). tet10 is not used (ADR-013). When every part is a body of revolution, always
revolve the section into hex8 (3°, 180°, or 360°). When a part is not a body of revolution,
refuse with a readable reason (REQ-ME-013). Always validate no zero/negative volume
elements (REQ-ME-021).

**Rationale**: ADR-014: a free full-3D tet mesh is out of reach for staging; step 3 is
section revolved by 180° or 360° into hex8.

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

## R10. Operator defaults (REQ-ME-067)

| Setting | Default | Basis |
|---------|---------|--------|
| `MESH_SECTOR_ANGLE_DEG` | `3` | ADR-014 / spike |
| `MESH_GENERATION_MAX_WAIT_SECONDS` | `1800` | Spec default 30 min |
| `MESH_GENERATION_MAX_RUNTIME_SECONDS` | `1200` | < wait; SC-001 target ≪ this |
| `MESH_ELEMENT_LIMIT` | `20000` | ADR-012: Skyline contact models of about 5,000 to 20,000 equations should solve in seconds on the staging VM. ADR-014: Skyline is not recommended for large problems, and a 180°/360° revolve at 0.1 mm is about 15,000 or 30,000 hex8 for the seal alone. The 3° reference sector is well below 20,000. A 180°/360° job at that density may be **refused** up front (REQ-ME-012) until sizes are larger or the solver changes. |
| `MESH_QUALITY_THRESHOLD` | `0.3` | R7 |
| `MESH_VIEW_SURFACE_ELEMENT_LIMIT` | `250000` | Reference sector well below; protects browser (REQ-ME-044) |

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
