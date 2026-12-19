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

**Decision**: Pin `netgen-mesher` to the exact version validated in spike 2. For a **sector**
mesh: Netgen triangles of the part section at **twice** the part's `max_mesh_size_mm`, each
triangle split into three quads, then revolve by the sector angle into **hex8**. Reject a
result that is not all-hex (Netgen silently ignores bad parameters). Import Netgen only in
`simulation_setup/internal/mesher.py`; add an import-linter forbidden contract like OCP.

**Rationale**: ADR-013 measurements: hex8 within ~3 % of the partner force reference; tet4
locks; licence LGPL-2.1 (commercial use OK). Spike meshing time ≪ 1 s for the seal section.

**Alternatives considered**: Gmsh (GPL — rejected in ADR-013); own O-grid (circle-only);
FEBio Studio meshers (not headless / wrong licences).

## R3. Held-stiff parts vs ADR-014 rigid steel

**Decision**: This feature meshes **every** part as a solid volume mesh, including parts that
are "held stiff" (REQ-ME-006). For sector setups, steel parts use the same section→revolve
hex path as the seal, honouring each part's `max_mesh_size_mm`. ADR-014's rigid shell
outlines for steel are **out of scope** here; they belong to solver model generation.

**Rationale**: The spec deliberately keeps the mesh independent of boundary conditions.
ADR-013's note that steel sizes "have no effect" applies to the *solver* wedge model, not to
this stored mesh / preview.

**Alternatives considered**: Skip meshing steel and only store outlines — would violate
REQ-ME-006 and leave empty stats for Housing/Seating.

## R4. Sector choice and angle (ADR-014 / REQ-ME-013)

**Decision**: Default sector angle **3°** (`MESH_SECTOR_ANGLE_DEG`, REQ-ME-067). Detect
solids of revolution with the spike approach: sample surface points, test the three **global**
axes through the bounding-box **centre**, tolerance **0.01 mm** (sewing tolerance of spec
003 R2), plus a volume vs revolved-section check when productised (#100 can tighten later).
Sector only if **all** parts pass and **every** prescribed movement and force is parallel to
that axis; fixations do not affect the choice. Record axis, angle, and cut-plane node sets
with the mesh (REQ-ME-013, REQ-ME-014).

**v1 limitation**: an assembly whose revolution axis is not a global x/y/z axis, or whose
solids sit off the bounding-box centre, is **not** recognised as a sector and is meshed in
full 3D. That is in the spec's out-of-scope list. The element limit (REQ-ME-012) still
refuses a job whose estimate exceeds `MESH_ELEMENT_LIMIT`.

**Rationale**: Spike and ADR-014; matches the spec clarification of 2026-12-09.

## R5. Edge-length factor 1.25 (REQ-ME-005)

**Decision**: Keep **1.25×** `max_mesh_size_mm` as the hard acceptance check on section-plane
edges (and on all edges for full 3D). Netgen's 2× triangle size before split is an
implementation detail to *target* the requested size; the 1.25 factor is the product
guarantee.

**Rationale**: Spec assumption; meshers overshoot slightly. Spike hex edges were near the
requested size after split.

## R6. Full 3D path

**Decision**: When REQ-ME-013 does not apply, mesh each solid with Netgen as a **volume**
mesh at `max_mesh_size_mm`. Prefer hex/prism output when Netgen can produce it for the
shape; otherwise tetrahedra. Always validate no zero/negative volume elements
(REQ-ME-021). Element estimate (REQ-ME-012) must refuse huge full-3D jobs before start.
ADR-013: the whole O-ring at 0.1 mm has **362,000 (Netgen) to 421,000 (Gmsh)** tetrahedra
and takes **16 to 28 s** to mesh.

**Rationale**: Spec requires full 3D for non-axisymmetric or off-axis loads. The element
limit of 500,000 is **above** that full-ring count, so a reference-case fallback that meshes
only the O-ring in full 3D is allowed; housing and seating at the reference sizes add more
elements and may push the estimate over the limit. See R10 for the intended behaviour.

## R7. Quality measure (REQ-ME-031)

**Decision**: Documented measure = **scaled Jacobian** mapped to \[0, 1\] for hex/quad
(1 = ideal), as used in the spike notes. For tets, use normalised inradius/circumradius
\[0, 1\]. Default quality threshold **0.3** (`MESH_QUALITY_THRESHOLD`): warn only
(REQ-ME-032), do not fail.

**Rationale**: Same metric as spike tables; threshold below spike worst hex (~0.65) so
normal Netgen trisplit meshes do not warn spuriously, but inverted/near-flat still fail via
REQ-ME-021.

## R8. Process / packaging (Netgen + OCP)

**Decision**: Call Netgen **in-process** in the worker (no `subprocess` — only
`solver_adapter` may spawn). Pass shapes as BREP files on `STORAGE_DIR` if needed. Before
merge: confirm Netgen + `cadquery-ocp` on Linux x86-64 (#101). If they clash, ship a
**mesh worker image** that has Netgen but not OCP and reads BREP already written by the
geometry import; same code module, different compose service.

**Rationale**: Constitution / AGENTS.md process rule; ADR-013 open risk.

**Validation note (T049 / T050, 2026-12-18)**: `netgen-mesher==6.2.2608` is pinned and
imports cleanly on Windows amd64 in the local venv. Linux x86-64 image dual-OCCT check
(#101) and amd64-only deploy note (#99) remain open until Docker daemon / staging image
build can import both `netgen` and `OCP` in one container. Compose comments document the
amd64 requirement; LGPL notice obligations stay as in ADR-013.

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
| `MESH_ELEMENT_LIMIT` | `500000` | Above the reference **sector** (~10³) and above the full O-ring at 0.1 mm (362k–421k tets, ADR-013). Intended: that full-ring fallback is **allowed** and is expected to mesh in well under a minute on the spike machine (16–28 s). The three-part reference assembly in full 3D may exceed 500k and is then **refused** up front with REQ-ME-012. Operator can lower the limit on staging. |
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
