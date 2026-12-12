---
status: accepted
date: 2026-12-01
decision-makers: FEBio Web Platform team (5 members)
consulted: Claude Code (drafting agent)
informed: Course supervisors
---

# ADR-007: Read CAD files with Open CASCADE via cadquery-ocp

## Context and Problem Statement

Designers upload their component as a CAD file (spec 003, REQ-SI-010 to REQ-SI-028).
The project partner provided example models as STEP, IGES and Parasolid. The backend must find the
solid parts in a file, measure them and produce a triangulated preview. Which library reads
the files?

## Decision Drivers

1. Reads STEP and IGES reliably, including the files the project partner provided.
2. Open-source licence that allows commercial use (constitution, Technical Constraints).
3. Installs with `uv` from PyPI and runs in the existing Docker image.
4. Can also serve later features (meshing preparation, symmetry cuts).

## Considered Options

- Open CASCADE Technology (OCCT) via `cadquery-ocp`
- OCCT via `pythonocc-core`
- Gmsh's OCCT-based reader
- FreeCAD as a library

## Decision Outcome

Chosen option: **OCCT via `cadquery-ocp`**, imported only in
`febio_platform/geometry/internal/cad_kernel.py`. An import-linter contract forbids `OCP`
imports everywhere else. `python-multipart` is added as well, because FastAPI needs it to
receive uploaded files.

Measured on 2026-12-01 with cadquery-ocp 8.0.1.1.0 on Python 3.13
([research R1, R2](../../specs/003-simulation-input-setup/research.md)): both provided STEP
files give three valid solids; `oring_assembly.iges` gives three solids after sewing;
`circular_model.igs` has one part whose surfaces do not close and is rejected; the
provided non-STEP `.stp` file is refused by the reader. Reading takes well under a second.

Parasolid (`.x_t`) is **not** supported: the open-source OCCT has no reader for it (Open
CASCADE sells one as a commercial add-on), and the few open-source community parsers cover
only part of the format and are not mature enough to rely on (spec 003 research R3).

### Consequences

- Good: one kernel covers reading, measuring, sewing and triangulation; the same kernel can
  later prepare geometry for meshing.
- Good: licences fit. OCCT is LGPL-2.1 with the Open CASCADE exception, the bindings are
  Apache-2.0, `python-multipart` is Apache-2.0. We use them unmodified.
- Bad: the wheel is large, so the backend image and CI installs grow.
- Bad: the bindings have no complete type stubs; `mypy` ignores missing imports for `OCP.*`,
  and the kernel file returns plain typed dataclasses so the rest of the code stays strict.
- Risk: a native crash on a malformed file ends the worker process. Parsing therefore runs
  only in workers, never in the API process; the jobs module reports such a job as failed
  (`worker_lost`) and the setup shows a readable failure.
- Verified (spec 003 research R1): Linux wheels exist and import for x86-64 and arm64 in
  `python:3.13-slim`; the image needs the system library `libgl1`.
- Bad: `cadquery-ocp` depends on `vtk`, which we do not use. It accounts for most of the
  image growth (about 78 MB to about 400 MB).

## Pros and Cons of the Other Options

- **`pythonocc-core`**: same kernel and capabilities, but distributed through conda, which
  does not fit the uv toolchain (ADR-005).
- **Gmsh reader**: convenient if Gmsh is later chosen for meshing, but GPL-2.0-or-later, and
  it hides the B-rep details needed for sewing and per-part measurements.
- **FreeCAD**: very capable, but a large desktop application that is awkward to install and
  run headless in a slim container.
