---
status: proposed
date: 2026-12-16
decision-makers: FEBio Web Platform team (5 members)
consulted: Claude Code (drafting agent)
informed: Course supervisors, project partner
---

# ADR-013: Mesh the seal section with Netgen and revolve it into hexahedra

## Context and Problem Statement

The platform has to turn a ready setup into a finite-element mesh that FEBio can solve
(#44). The model is a wedge of a body of revolution (ADR-014), so what has to be meshed is
the planar section of the seal, with the designer's maximum mesh size (spec 003, REQ-SI-070
to REQ-SI-072). The seal is nearly incompressible rubber in sliding contact. Which mesh
generator do we use, and which element type?

The product is meant for commercial use. The constitution requires open-source
dependencies with a licence that allows it, and #75 sets "no GPL tools" as the default
while the project partner's answer on licences is open.

## Decision Drivers

1. **Licence**: open source, usable in a commercial product that may be handed to the
   project partner. This is a knock-out criterion, not one weight among others.
2. Element types that work in FEBio for nearly incompressible rubber with contact.
3. Meshes the section of the reference seal from the CAD kernel's shapes (ADR-007) with a
   per-part size, reliably and in seconds.
4. Result quality: the reference case within tolerance (constitution Principle II).
5. Installs in the backend image with `uv` and runs in a worker.

## Considered Options

- **Netgen** (`netgen-mesher` from PyPI)
- **Gmsh** (`gmsh` from PyPI)
- **Our own structured mesh** (the O-grid of solver spike 1)
- **FEBio Studio's meshers**
- Other open-source meshers (fTetWild, MeshPy, pygalmesh, TetGen wrappers, MMG)

## Decision Outcome

Chosen option: **Netgen** meshes the section; our own code revolves the section mesh into
one layer of **hex8** elements. The default is Netgen's triangle mesh with every triangle
split into three quadrilaterals: it always gives an all-hexahedral mesh for any section
shape and had the best results below. Netgen's quad-dominated mode is the alternative; it
leaves a few triangles, which become wedge elements. Pure triangle meshes are not used.

Netgen is LGPL-2.1, is used unmodified as a library, and is replaceable behind one function
(section shape and size in, nodes and elements out). The O-grid of spike 1 stays in the
spike as a reference mesh for circular sections; it is not product code.

### Measurements (solver spike 2, #42, 2026-12-16)

Same generated model (ADR-014), the project partner's Yeoh material, 3° wedge, mesh size
0.1 mm, FEBio 4.13. Reference peaks: 3.893 N (friction 0.01) and 5.177 N (friction 0.05).

| Seal mesh | Elements | Peak, friction 0.01 | Peak, friction 0.05 |
|---|---|---:|---:|
| Netgen triangles, each split into 3 quads | 252 hex8 | 3.889 N (−0.1 %) | 5.136 N (−0.8 %) |
| Netgen quad-dominated | 296 hex8 + 12 penta6 | 3.909 N (+0.4 %) | 5.027 N (−2.9 %) |
| Gmsh quads (recombined) | 219 hex8 | 3.901 N (+0.2 %) | 5.049 N (−2.5 %) |
| Gmsh triangles, each split into 3 quads | 366 hex8 | 3.887 N (−0.2 %) | not run |
| Own O-grid | 336 hex8 | 3.994 N (+2.6 %) | 5.098 N (−1.5 %) |
| Gmsh triangles | 454 penta6 | 4.099 N (+5.3 %) | not run |
| Netgen triangles | 368 penta6 | stopped at 2.2 mm travel | not run |
| Gmsh tetrahedra of the wedge solid | 4,092 tet4 | 6.976 N (+79 %) | not run |
| Netgen tetrahedra of the wedge solid | 3,261 tet4 | 6.814 N (+75 %) | not run |
| Gmsh quadratic tetrahedra | 639 tet10 | not finished in the time box | not run |
| Netgen quadratic tetrahedra | 421 tet10 | 4.104 N (+5.4 %) | not run |

- **Element type decides more than the mesher.** Every hexahedral mesh is within 3 % of
  the reference at the peak. Linear tetrahedra lock: they overestimate the force by 75 to 79 %. Wedge
  elements from triangles are 5 % off or do not finish. FEBio uses its three-field
  formulation for nearly incompressible materials with hex8 by default (FEBio User Manual
  4.7, sections 3.7.1 and 4.1.2). Quadratic tetrahedra (tet10) do not lock like tet4: the Netgen
  tet10 mesh finished after the time box at +5.4 %, with 25 minutes of solver time
  (the Gmsh one was not waited for). That is less accurate and much slower than hex8, so they
  remain a fallback for geometry that cannot be meshed by revolving a section.
- **Meshing time** is below one second for every candidate on the section and on the wedge.
- **Full 3D for comparison**: the whole O-ring at 0.1 mm has 362,000 (Netgen) to 421,000
  (Gmsh) tetrahedra and takes 16 to 28 s to mesh. This is why ADR-014 chooses the wedge.
- **One process**: Netgen, Gmsh and the CAD kernel (`cadquery-ocp`) load side by side in
  one Python process without a clash; shapes are passed as BREP files.

### Consequences

- Good: the licence question is settled without waiting for the project partner (#75,
  question 8). Netgen's own OCCT build (`netgen-occt`) is LGPL as well.
- **Obligations of the LGPL.** Handing an image to the project partner is distribution.
  For `netgen-mesher` and `netgen-occt` it requires shipping the LGPL-2.1 text and the
  copyright notices, offering the corresponding source (or naming the exact upstream
  version), and leaving the recipient able to replace the library; the wheel links
  dynamically, which allows that. The same holds for OCCT in `cadquery-ocp` (ADR-007).
  To be done when the image is built (#99) and confirmed with the partner (#75).
- Good: hexahedra at the reference accuracy without a GPL tool and without writing a
  quadrilateral mesher ourselves.
- Bad: **no Linux arm64 wheel.** `netgen-mesher` 6.2.2608 has wheels for Linux x86-64,
  macOS and Windows only (the same holds for `gmsh`). The staging VM and CI are x86-64, but
  Docker on Apple-silicon laptops builds for arm64, where the install fails. Options are in
  #99 (amd64 images, a separate mesher image, Debian's `python3-netgen` 6.2.2501, or a
  source build).
- Bad: the wheel brings a second copy of OCCT (about 140 MB of libraries plus 29 MB for
  Netgen) next to the one in `cadquery-ocp`.
- Bad: Netgen silently ignores unknown meshing parameters. `quad_dominant` instead of
  `quad_dominated` gives triangles without an error. The product code must check that the
  mesh contains the element types it asked for.
- Bad: splitting triangles gives valid but less regular quadrilaterals (mean scaled
  Jacobian 0.80 against 0.96 for quad-dominated meshes). The force results above do not
  suffer from it.
- New library: this ADR is the record that AGENTS.md rule 6 requires. The import belongs in
  one internal file, like `OCP` in `cad_kernel.py` (ADR-006, ADR-007).
- Not decided here: meshing the steel parts. They are rigid surfaces in the wedge model
  (ADR-014), so they need a subdivided outline, not a mesher. If elastic steel parts are
  ever needed, Netgen's section mesh covers them too.

## Pros and Cons of the Other Options

- **Gmsh**: the most capable candidate. All-quadrilateral recombination, transfinite and
  extruded hexahedra, good documentation, and the reference result is as good as Netgen's.
  **Rejected on the licence**: GPL-2.0-or-later with an exception for four named libraries
  only. Its authors state that "you cannot integrate this version of Gmsh (in full or in
  parts) in any closed-source software you plan to distribute (commercially or not)", and
  that the Python API counts as linking; a commercial licence is available on request
  (gmsh.info, "Licensing"). Calling the `gmsh` executable as a separate process is commonly
  seen as the boundary, but there is no statement from the authors on it, and it would
  still put a GPL program into our images.
- **Our own structured mesh**: no dependency and no licence question. It handles circular
  sections only; X-rings, lip seals or rectangular sections would each need their own
  block layout. Useful as a reference mesh, not as the product's mesher.
- **FEBio Studio's meshers**: FEBio Studio is MIT, but it is a desktop application whose
  meshers are TetGen (AGPL-3.0 or a paid licence), Netgen and MMG. They produce tetrahedra,
  and no documented headless or command-line meshing mode was found.
- **Other meshers**: none of those checked offers quadrilaterals or hexahedra under a
  permissive licence with pip wheels. fTetWild (MPL-2.0) and MMG (LGPL) make tetrahedra
  only; MeshPy and the `tetgen` package wrap TetGen (AGPL) and Triangle; pygalmesh and
  pymeshlab are GPL.

## More Information

- Scripts and numbers: `spikes/042-mesher-idealisation/` (`meshers.py`, `build_feb.py`,
  `NOTES.md`).
- Licence sources, read on 2026-12-16: gmsh.info/LICENSE.txt and gmsh.info "Licensing";
  the Netgen repository's LICENSE and the PyPI metadata of `netgen-mesher`; the FEBio
  Studio repository's LICENSE and CMakeLists.txt; the TetGen LICENSE. This is the team's
  reading of the licences, not legal advice.
