# Research: Simulation Input Setup

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Date**: 2026-12-01

This document resolves every open technical question from the plan's Technical Context.
Decisions that introduce a framework or library are also recorded as ADRs in `docs/adr/`
(ADR-007 to ADR-009), as the constitution requires.

Already decided by earlier features and reused unchanged: FastAPI, Celery + Valkey,
PostgreSQL + SQLAlchemy + Alembic, structlog, uv/Ruff/mypy/pytest, import-linter (ADR-001 to
ADR-006); Angular 22 + Angular Material (ADR 0001).

Statements marked **measured** were checked on 2026-12-01 against the files the project partner
provided. Statements marked **verify** are from general knowledge and must be confirmed by
the task that implements them.

**Status (2026-12-04)**: all six user stories are implemented. The "verify" items were
confirmed by their tasks: R1 in the container (T004), R12 against two secondary sources
(T005). R17 is the one open point (see there). R14 and R15 are implemented as decided; the
order of the readiness findings and the report for a setup without geometry are stated in
[data-model.md](data-model.md#readiness-report-not-persisted).

---

## R1. Reading CAD files: geometry kernel

- **Decision**: **Open CASCADE Technology (OCCT)** through the **`cadquery-ocp`** Python
  bindings, used only inside `geometry/internal/`.
- **Rationale**: OCCT is the standard open-source B-rep kernel. It reads STEP and IGES,
  finds solids, computes bounding boxes and volumes, sews surfaces and triangulates for
  display. `cadquery-ocp` installs from PyPI as a binary wheel, so it fits `uv` and Docker
  without a system-wide OCCT build.
- **Measured** (cadquery-ocp 8.0.1.1.0, Python 3.13, macOS arm64):

  | File | Result | Time |
  |------|--------|------|
  | `oring_assembly.step` | 3 valid solids | read 0.04 s, triangulation 0.03 s |
  | `circular_model.stp` | 3 valid solids | read 0.03 s |
  | `oring_assembly.iges` | 0 solids; after sewing 3 closed shells → 3 solids | read 0.35 s |
  | `circular_model.igs` | 0 solids; after sewing 2 closed shells + 1 open shell | read 0.02 s |
  | `oring_assembly.stp` (699 bytes, not STEP) | reader returns failure | — |

  Part sizes in the v2 STEP file: 21.84 × 4.48 × 21.84 mm, 17.29 × 4.00 × 17.29 mm and
  17.90 × 1.50 × 17.90 mm (the O-ring, volume 91 mm³).
- **Licences**: OCCT is LGPL-2.1 with the Open CASCADE exception; `cadquery-ocp` bindings are
  Apache-2.0. Used as an unmodified library; commercial use is allowed.
- **Alternatives considered**: `pythonocc-core` (same kernel, but distributed through conda,
  which does not fit the uv-based toolchain); Gmsh's built-in OCCT reader (GPL-2.0+, and a
  mesher is out of scope here); FreeCAD as a library (very large, awkward headless install);
  writing a STEP parser (not realistic).
- **Verified in the container** (T004, 2026-12-01, `python:3.13-slim`, Docker 28.5 on an
  Apple-silicon machine; x86-64 built and run under emulation):

  | Platform | Wheel | Import | Image size (`docker image inspect`) |
  |----------|-------|--------|-------------------------------------|
  | linux/arm64 | `manylinux_2_28_aarch64` | ok | 78 MB before → 402 MB after |
  | linux/amd64 | `manylinux_2_28_x86_64` | ok | 419 MB after |

  - One system library had to be added: `libgl1`. Without it the import fails with
    `ImportError: libGL.so.1: cannot open shared object file`.
  - `oring_assembly.step` read inside the arm64 container gives the same result as on
    macOS: 3 solids with volumes 579.7, 775.0 and 91.0 mm³.
  - `/data` exists in the image and is writable by user `app`.
  - **Size**: most of the growth is not the kernel. `cadquery-ocp` declares `vtk` as a
    dependency, which brings `matplotlib`, `numpy`, `pillow` and others. On disk in the
    virtual environment: `vtkmodules` 639 MB, `OCP` + `cadquery_ocp.libs` 273 MB. This
    feature does not import `vtk`. Accepted for now; removing it from the image is a
    possible later optimisation and needs a check that `import OCP` still works without it.
- **ADR**: [ADR-007](../../docs/adr/ADR-007-cad-kernel.md).

## R2. What counts as a part, and the IGES files

- **Decision**: A part is one **solid** in the file. Faces that belong to no solid (all
  faces of an IGES file, but also loose surfaces beside solids in a STEP file) are sewn
  (tolerance 0.01 mm); each **closed** shell becomes one solid, with its orientation
  corrected so that its volume is positive. If any face is left over that is not part of a
  closed shell, the whole import fails with the "open surfaces" message (REQ-SI-028), also
  when the file holds solids besides it and also when no surface closes at all. "No solid
  parts" (REQ-SI-016) is reported only for a file without any surface. A solid without
  volume fails the import with its own message.
- **Part names (checked 2026-12-03 on the provided STEP files)**: the only names that
  differ per part are those of the solids (`MANIFOLD_SOLID_BREP`: `Assembly`, `Assembly.2`,
  `Assembly.3`). The files hold a single `PRODUCT` (`Assembly`, in the v1 file `Part1`) for
  all three solids, so reading product names (XCAF) would give every part the same name.
  The solid names are therefore kept as the initial part names (REQ-SI-020); the designer
  renames them. Files exported as one product per part are not available to test with.
- **Mirrored placement**: the kernel counts a solid placed by a mirroring transformation as
  inside-out (negative volume). It is reversed like a sewn inside-out shell; the
  triangulation then needs no further correction (tested with a mirrored box).
- **Known limitation**: a hollow part given as surfaces only (outer skin and a separate
  inner cavity skin) is imported as two parts, and the outer part's volume includes the
  cavity. Solids with cavities in STEP files are not affected. Not handled in this feature.
- **Rationale**: Measured above. Sewing `oring_assembly.iges` gives the same three parts
  as the STEP file (volumes within 0.3 %), but one comes out inside-out (volume −581 mm³), so
  orientation must be fixed. In `circular_model.igs` one part's surfaces do not close;
  importing the other two would silently drop a part, which a non-expert could not notice.
- **Alternatives considered**: import what closes and warn (rejected: silent data loss);
  reject IGES entirely (rejected: the v2 file works, and the project partner provided the format);
  try to heal open shells (rejected: unpredictable results).

## R3. Parasolid (`.x_t`)

- **Decision**: Not supported. `.x_t` uploads are rejected by the extension check
  (REQ-SI-011) with a message naming STEP and IGES.
- **Rationale**: Parasolid is the native format of a commercial Siemens kernel. The
  open-source OCCT has no reader for it; Open CASCADE sells one as a commercial add-on
  (Parasolid Import SDK). Every provided model also exists as STEP, and the provided `.x_t`
  file (1,468 bytes) is too small to be a real model, so there is no file to test with.
- **Checked on 2026-12-02**: a few small community projects parse `.x_t` without a
  Parasolid licence (for example `xtopen` and `parasolid-kit`, both MIT). They are young,
  state that they cover only part of the format, and were not tried here. None of them is
  part of an established kernel. They are not used: a reader that silently drops or
  misreads geometry is worse for a simulation than a clear "export as STEP". Worth
  re-evaluating if the project partner's designers can export only Parasolid.
- **Alternatives considered**: commercial converters (violates the open-source constraint);
  a community `.x_t` parser converting to STEP (see above); asking users to convert (this
  is what the error message does).

## R4. Upload validation before any parsing

- **Decision**: The API process never parses CAD content. It only:
  1. checks the extension against `.stp .step .igs .iges` (case-insensitive);
  2. limits the size at three points (REQ-SI-013). FastAPI hands an `UploadFile` to the
     endpoint only after the framework has received the whole request body into a
     temporary file, so a check inside the endpoint alone would come too late:
     - a request whose `Content-Length` is above `MAX_UPLOAD_BYTES` plus 1 MiB (room for
       the multipart envelope) is answered with 413 before any of the body is read;
     - a small ASGI middleware in `core/`, configured in `app/main.py` for the upload
       route, counts the bytes as they arrive and answers 413 at the same threshold, which
       covers requests without or with a wrong `Content-Length`;
     - `store_upload` copies the file part to storage with an exact cap of
       `MAX_UPLOAD_BYTES` and rejects an empty file;
  3. sniffs the format: STEP must start with `ISO-10303-21;` (after optional byte-order
     mark and whitespace); IGES must have fixed 80-character records with the section
     letter `S` in column 73 of the first line;
  4. stores the file under a server-generated name and submits the import job.
- **Rationale**: Fulfils REQ-SI-011 to REQ-SI-014 and REQ-SI-017 with cheap, deterministic
  checks. The 699-byte `.stp` fails step 3. Real parsing happens in the worker (R5).
- **New dependency**: `python-multipart` (Apache-2.0), required by FastAPI for file uploads.
  Covered by ADR-007.
- **Alternatives considered**: parse in the request (violates the "no long work in a
  request" rule and exposes the API process to kernel crashes); `libmagic` (does not know
  STEP/IGES better than the two-line sniff above).

## R5. Background import and failure handling

- **Decision**: One job type, `geometry_import`, registered by `simulation_setup` through
  `jobs.register_job_type` with `max_runtime_seconds=300`. Its handler calls the public
  `geometry.process_geometry(geometry_id)` and then switches the setup to the new geometry.
  The import state shown to the user is derived on read from the geometry row **and** the
  job row: if the job is `failed` (including `timeout` and `worker_lost`) while the geometry
  still says `processing`, the import is reported as `failed` with a readable reason.
  The same holds when more than `GEOMETRY_IMPORT_MAX_WAIT_SECONDS` (default 600) have
  passed since the upload (REQ-SI-029). The full rule table, including the state between
  "geometry row is ready" and "setup has taken it over", is in data-model.md ("State
  transitions").
- **Rationale**: The handler lives in `simulation_setup` because the layers allow it to call
  `geometry` and not the reverse. Deriving the state on read needs no extra reconciler and
  covers a kernel crash that kills the worker (spec 001 marks such a job `worker_lost`).
  The time limit is needed because spec 001's reconciler only fails jobs that are
  `running`: a job that stays `queued` because no worker is up would otherwise leave the
  setup in "processing" for ever. Changing the jobs module to time out queued jobs was not
  chosen here because it changes spec 001; it can replace this rule later.
  The previous geometry is untouched until the new one is ready (REQ-SI-016, REQ-SI-018).
- **Alternatives considered**: a callback registry in `geometry` (more machinery for one
  caller); switching the setup lazily in a GET (writes inside reads).

## R6. Storing uploaded files and previews

- **Decision**: Files live on a directory given by `STORAGE_DIR` (default `/data`), a named
  Docker volume mounted into `api` and `worker`. Layout:
  `geometry/<geometry_id>/source` and `geometry/<geometry_id>/preview.glb`. Paths are built
  only from server-generated UUIDs. Who may write and delete a folder, and in which order,
  is fixed in data-model.md ("Files"): the database row decides, the worker finishes under
  a row lock, a delete removes the row before the files, and a sweep at worker start
  removes leftovers. This keeps the API from deleting a folder the worker is writing to.
- **Rationale**: API and worker need the same files; a shared volume is the simplest thing
  that works in Compose and maps to a persistent volume on Kubernetes or Azure later. The
  original file name is kept only as text in the database (REQ-SI-017).
- **Alternatives considered**: PostgreSQL `bytea`/large objects (50 MB values strain
  backups and memory); S3-compatible object storage such as MinIO (extra service, and
  MinIO's AGPL licence needs its own review); deferred until deployment needs it.

## R7. Geometry is immutable and shared by duplicated setups

- **Decision**: A geometry record and its files never change after import. Setup-specific
  data (part names, mesh sizes, materials, loads) lives in the setup's own rows that point
  to the geometry's bodies. Duplicating a setup copies those rows and points to the same
  geometry. A geometry is deleted when the last setup that uses it is deleted or replaces it.
  "Last" is decided by the database: `setup.geometry_id` is a foreign key with
  `ON DELETE RESTRICT`, so a duplicate created at the same moment keeps the geometry
  (data-model.md, "Concurrency and consistency").
- **Rationale**: REQ-SI-006 and REQ-SI-007 without copying files, and the preview can be
  cached by the browser forever.

## R8. Preview format

- **Decision**: The worker triangulates each solid (linear deflection 0.1 % of the model's
  bounding-box diagonal, angular deflection 0.3 rad) and writes one **binary glTF 2.0**
  file (`.glb`) with one mesh node per body, named with the body's ID. The writer is a
  small internal function (positions, normals, indices); no extra library.
- **Rationale**: glTF is the standard web 3D format and loads with three.js's stock loader.
  Measured triangle counts are small (about 11,000 for the whole v2 model). One node per
  body gives picking and highlighting for free.
- **Alternatives considered**: OCCT's own glTF writer (needs an XCAF document and
  RapidJSON-enabled builds; not guaranteed in the wheel); JSON arrays (several times
  larger, custom loader); STL (no per-part structure).

## R9. 3D viewer in the frontend

- **Decision**: **three.js** with its `GLTFLoader` and `OrbitControls`, wrapped in one
  Angular component (`ModelViewer`). Highlighting swaps the material of the selected body's
  mesh; picking uses a raycaster on click; an axes indicator shows x, y, z (REQ-SI-026).
  Colours come from the Material theme tokens, read from CSS at runtime, so the viewer
  follows light/dark and the "no literal colours" rule.
- **Rationale**: three.js is MIT, the de-facto standard, and small enough when imported by
  module. Angular Material has no 3D component.
- **Testing consequence**: jsdom has no WebGL. Viewer logic that does not need a GPU
  (selection state, mapping body IDs to meshes, colour choice) is kept in plain functions
  with unit tests; rendering and picking are covered by Playwright in Chromium.
- **Alternatives considered**: Babylon.js (Apache-2.0, heavier, more engine than needed);
  `<model-viewer>` web component (no per-part picking); vtk.js (BSD, aimed at scientific
  results; a candidate for the results feature, not needed here).
- **ADR**: [ADR-008](../../docs/adr/ADR-008-3d-viewer.md).

## R10. How the frontend talks to the backend

- **Decision**: Angular `HttpClient` with TypeScript types **generated** from
  `backend/openapi.json` by `openapi-typescript` (MIT, development-only) into a committed
  file, plus a CI check that the file is up to date. The browser calls same-origin `/api/…`;
  nginx (production image) and the Angular dev server (`proxy.conf.json`) forward `/api/`
  to the backend. The frontend becomes a `frontend` service in `compose.yaml`.
- **Rationale**: Types from the API description keep frontend and backend in step
  (Principle V) without hand-written models. Same-origin calls need no CORS configuration
  and work with a future Content-Security-Policy. nginx needs `client_max_body_size` above
  the upload limit.
- **Alternatives considered**: a fully generated Angular client (large generated code,
  generator runs on Java or lags Angular versions); hand-written interfaces (drift);
  CORS with two origins (more configuration, weaker defaults).
- **ADR**: [ADR-009](../../docs/adr/ADR-009-frontend-api-access.md).

## R11. Material models and their parameters

- **Decision**: Three models at first, each with a fixed parameter set and fixed units; a
  fourth, `yeoh`, was added on 2026-12-16 (below):

  | Model | Parameters |
  |-------|------------|
  | `linear_elastic` | Young's modulus E [MPa] > 0; Poisson's ratio ν, 0 ≤ ν < 0.5 |
  | `neo_hooke` | C10 [MPa] > 0; bulk modulus K [MPa] > 0; optional Shore A hardness it was estimated from |
  | `mooney_rivlin` | C10 [MPa] > 0; C01 [MPa] ≥ 0; bulk modulus K [MPa] > 0 |
  | `yeoh` | C10 [MPa] > 0; C20 [MPa] and C30 [MPa], any finite number; bulk modulus K [MPa] > 0 |

  Every material also has a density [kg/m³] > 0.
- **Rationale**: These are the models on the project partner's FEM slide. C10/C01/K is the common
  textbook and Abaqus-style parameterisation that designers meet in data sheets. The solver
  adapter converts to FEBio's own inputs later (FEBio's `neo-Hookean` takes E and ν, its
  `Mooney-Rivlin` takes c1, c2, k: **verify** in the simulation feature), and converts
  density to solver units there.
- **Alternatives considered**: storing FEBio's native parameters (ties the data model to
  one solver, against Principle V); an Ogden model (not requested; can be added as a
  further model type; it needs only a new parameter set and the `CHECK` on `model`, see
  data-model.md).
- **Yeoh added (2026-12-16, #93, REQ-SI-044)**: the project partner's reference case uses a
  Yeoh material (#75), so the reference setup could only be entered with the provisional
  Neo-Hooke of R12.
  - Strain energy: W = C10·(I1−3) + C20·(I1−3)² + C30·(I1−3)³ plus a volumetric term.
  - C20 and C30 may be zero or negative: the partner's C20 is negative. Whether a set of
    coefficients is stable over the strains of a run is not checked; two simple rules warn
    instead (next entry).
  - The compressibility is entered as the bulk modulus K, like the other rubber models. A
    data sheet with the Abaqus-style D1 has K = 2 / D1; the form says so.
  - FEBio 4.13 has a `Yeoh` material with `c1`, `c2`, `c3` and `k`, which take C10, C20, C30
    and K unchanged (checked in solver spike 1, `spikes/021-oring-febio/NOTES.md`).
  - The table needed one change after all: the `CHECK` on `material.model` lists the models
    (migration `0011`).
  - The predefined rubber (REQ-SI-032) stays the Neo-Hooke estimate. Whether the partner's
    rubber becomes a predefined material is left open until the partner says whether their
    values may be shown to every user.

- **Warnings for Yeoh values (2026-12-16, #116, REQ-SI-108, REQ-SI-089)**: the values are
  saved and the user is warned; nothing is refused, because a material can still be usable
  at the small strains of one run.
  - Stiffness: with x = I1 − 3, the slope dW/dI1 = C10 + 2·C20·x + 3·C30·x² should stay
    above zero for every x ≥ 0. With C10 > 0 this holds exactly when C30 ≥ 0 and (C20 ≥ 0
    or C20² < 3·C10·C30). Otherwise the slope reaches zero at some strain and the rubber has
    no stiffness left there. This is a simple check, not a full stability analysis: it does
    not look at the strains a run reaches, so it can warn about a material that is fine for
    that run.
  - Bulk modulus: a warning below 100 · C10. The shear modulus at small strains is 2·C10,
    so K = 100·C10 is a Poisson's ratio of about 0.49; rubber is closer to 0.5. A D1 typed
    in as K (0.001 instead of 2000 MPa) is far below the limit. The limit is a judgement,
    chosen with the user on 2026-12-16.
  - The bulk modulus rule is for Yeoh only: that is where a data sheet gives D1 and the
    form asks for K. The other rubber models are not checked. The hardness estimate of R12
    gives K ≈ 199·C10 (Poisson's ratio 0.495), so it would pass the same limit.
  - The partner's values pass both rules (C20² = 2.3e-5 against 3·C10·C30 = 1.8e-3;
    K = 5127·C10).
  - The rules live in the backend (`materials.material_warnings`); the library and the
    readiness report show what the API returns. The form repeats the two rules to warn
    while the values are typed, like its other checks; the API stays the authority.
  - *Alternatives considered*: an endpoint the form asks on every change (a request per
    keystroke for two comparisons); warning only after saving (the form closes on save, so
    the user would have to find the warning in the list); the bulk modulus rule for all
    rubber models (not asked for in #116; Mooney-Rivlin would need its own limit, because
    its shear modulus is 2·(C10 + C01)).

## R12. Estimating Neo-Hooke coefficients from Shore A hardness

- **Decision**: Gent's relation gives Young's modulus from hardness `S`:

  ```text
  E [MPa] = 0.0981 · (56 + 7.62336 · S) / (0.137505 · (254 − 2.54 · S))
  G = E / 3          C10 = G / 2          K = 2·G·(1 + ν) / (3·(1 − 2ν))  with ν = 0.495
  ```

  For 50 Shore A: E ≈ 2.456 MPa, G ≈ 0.819 MPa, **C10 ≈ 0.409 MPa**, K ≈ 81.6 MPa. Allowed
  input range 30 to 90 (REQ-SI-042). The predefined rubber uses exactly these values.
- **Rationale**: A fixed, published rule of thumb, as the spec requires; E = 3G holds for an
  incompressible material; ν = 0.495 keeps rubber nearly incompressible while staying
  numerically friendly.
- **Source**: A. N. Gent, "On the relation between indentation hardness and Young's
  modulus", Rubber Chemistry and Technology 31 (4), 1958, 896–906,
  doi:10.5254/1.3542351.
- **Verified** (T005, 2026-12-01), against two secondary sources; the paper itself is
  behind a paywall and was not read:
  1. Wikipedia, "Shore durometer", section "ASTM D2240 hardness and elastic modulus": the
     formula with exactly the constants above, E in MPa, citing Gent 1958.
  2. A dental-materials article on Shore hardness and sample thickness (pocketdentistry.com)
     gives Gent's relation for the Shore A indenter as (56 + 7.66·S) / (0.1375·(254 − 2.54·S)),
     with rounded constants. Read as kgf/cm² (the 0.0981 factor above converts to MPa) it
     gives E = 2.466 MPa for 50 Shore A, 0.4 % above the value used here.

  Checked values for 50 Shore A: E = 2.456 MPa, G = 0.819 MPa, C10 = 0.409 MPa,
  K = 81.6 MPa. They are unchanged, so `data-model.md` and `quickstart.md` need no update.
  A unit test pins them (T053).
- **Limit of the formula**: source 1 states that the relation departs from measurements
  below 40 Shore A. The allowed input range stays 30 to 90 (REQ-SI-042); values from 30 to
  40 are less reliable. Whether the screen should say so is an open question for the spec.
- The predefined rubber is replaced when the project partner's material list arrives.
  **2026-12-16**: the partner's constants for the reference case arrived (R19). They are for
  a Yeoh model, which the library has since #93 (R11, REQ-SI-044), so a user can enter them
  as a material of their own. The predefined rubber is unchanged for now: whether the
  partner's values may be shown to every user is open (R11).
- **Alternatives considered**: a lookup table (same information, harder to cite); asking an
  LLM (forbidden as a first step by Principle IV, and unnecessary).

## R13. Meaning of fixing and moving a whole part

- **Decision**: A part with a fixation or a prescribed movement is "held stiff". What that
  means for the designer is defined in the spec (REQ-SI-057, REQ-SI-059). For the data
  model it means:
  - a **fixation** stores three booleans (x, y, z), at least one true;
  - a **prescribed movement** stores a translation vector (dx, dy, dz) in mm, not all zero,
    and prescribes the whole translation of the part (a zero component means "does not
    move in that direction");
  - a part has at most one fixation, one movement and one force;
  - a movement component that is non-zero in a direction the part is fixed in is the
    conflict of REQ-SI-054.
- **Rationale**: One entry per kind per part is enough for whole-part inputs and makes PUT
  semantics simple. Rotation of held-stiff parts is not offered; the simulation feature
  locks it.
- **Input form**: the screens offer "axis + distance" (for example −y, 4.0 mm) and "x/y/z
  components"; both produce the same vector (REQ-SI-051, REQ-SI-052).

## R14. Default maximum mesh size

- **Decision**: `default = round_to_2_significant_digits(smallest bounding-box extent / 10)`,
  never below 0.01 mm. For the reference O-ring (smallest extent 1.5 mm) this gives 0.15 mm.
- **Rationale**: Deterministic, depends only on the part (REQ-SI-070), and lands in the
  range of the project partner's example values (0.1 to 1.0 mm).

## R15. Readiness check

- **Decision**: A pure function `evaluate_readiness(setup) -> ReadinessReport` in
  `simulation_setup`, with one small rule per finding and stable finding codes. It runs on
  every read of a setup; nothing is stored.
- **Rationale**: REQ-SI-080 to REQ-SI-089; purely deterministic (REQ-SI-085, Principle IV:
  deterministic checks first); trivially unit-testable; the later "run simulation" feature
  calls the same function before submitting.

## R16. Material snapshots

- **Decision**: An assignment stores a JSON copy of the material (name, model, density,
  parameters) plus `source_material_id` and `source_version`. Each library material has an
  integer `version` that increases on every edit. The "library changed" note is shown when
  the source is gone or its version is higher.
- **Rationale**: REQ-SI-038, REQ-SI-039, REQ-SI-048, REQ-SI-049 with one comparison and no
  history table.

## R17. Test fixtures

- **Status (2026-12-04, end of spec 003)**: the provided files are **not in the
  repository**; every automated test uses generated files (below). The question to
  the project partner is still open (T002). Nothing in the code depends on the answer.
- **2026-12-06**: the question is part of the consolidated message to the project partner (#75).
  The quickstart walk-through (T096) used the generated stand-ins, so SC-002 with the
  provided files was not repeated by hand.
- **First decision, not carried out**: The six provided files used by SC-002 are committed
  under `backend/tests/fixtures/geometry/` (about 1.4 MB in total) and reused by the
  Playwright tests.
- **Open point for the team**: these are the project partner's files. Whether they may be stored
  in the team's GitHub repository is not answered yet.
- **Until then (2026-12-03)**: the files are **not committed**. The tests generate
  equivalent files with the kernel (`backend/tests/fixtures/geometry/generate.py`): two
  rings and a torus with the bounding boxes of the v2 assembly, as STEP with named solids,
  as IGES surfaces, as IGES with one face removed, and a STEP file with a single face. The
  tests that check the provided files themselves (SC-002) run when a developer has copied
  them into the git-ignored folder `backend/tests/fixtures/geometry/reference/` and are
  skipped otherwise, so they do not run in CI. If the team may commit the files, they move
  into that folder and the ignore rule is removed.
- **2026-12-16, answer from the project partner (#75)**: the partner sent the model and
  results of the reference case on 9 Dec (R19) but did not answer whether the provided
  files may be committed. Nothing changes: the files stay local and git-ignored, and the
  tests keep using the generated files.
- **Found while generating**: a part bounded by a single closed surface (torus, sphere)
  is not put into a shell by sewing. The kernel code therefore also accepts a face that is
  closed in itself as a part (`cad_kernel._single_face_shell`); otherwise an IGES file with
  a ball or a ring of round cross-section would be refused as "open surfaces".

## R18. Where the 002 demo page goes

- **Decision**: `/` redirects to `/setups`. The temporary theme demo moves to `/theme-demo`
  and the existing Playwright tests that open `/` for the demo are pointed there.
- **Rationale**: Spec 002 calls the demo temporary and says it "will be replaced by real
  screens"; no REQ-FE requirement names the path, so spec 002 does not change.

## R19. Reference case: the project partner's model and results

Recorded on 2026-12-16 from the answers to the consolidated questions (#75). The project
partner sent their solver input and a results table for the O-ring mounting case on
2026-12-09. Both stay local and are not in the repository (R17); the values below are
overall values that the tests and specs may use.

| # | Question (#75) | Answer |
|---|---|---|
| 1 | Material model and constants | **Yeoh**: C10 = 0.3901 MPa, C20 = −0.0048 MPa, C30 = 0.0015 MPa, D1 = 0.001 (K = 2/D1 = 2000 MPa, nearly incompressible). Density 1.4e-9 t/mm³ (1400 kg/m³). |
| 2 | Idealisation | Abaqus/Standard, 3D **half-model** (180°) with a symmetry plane, large deformation. The O-ring is meshed with hybrid hexahedra. Two steps: "Fitting" (resolves the interference), then "Mounting" (housing −4.0 mm in y). |
| 3 | Force normalisation | The quoted 1.9 N and 2.6 N are **half-model** forces. Full-model peaks: **3.89 N at 2.43 mm** travel (friction 0.01) and **5.18 N at 2.62 mm** (friction 0.05). The force is the sum of the reaction forces on the seating's fixed nodes. |
| 4 | Reference curve as data | Received for both friction values: force over housing travel from 0 to 4 mm. The contact pressure result is **not included**. |
| 5 | Acceptable tolerance | **Not answered.** |
| 6 | Rigid housing and seating | **Not answered directly.** The partner models steel as elastic (E = 210000 MPa, ν = 0.3). Team decision: rigid steel parts reproduce their curve (solver spike 1, #21), so rigid is acceptable for this case. |
| 7 | Interference | Resolved in the "Fitting" step with the solver's interference-fit contact initialisation; the contact uses an exponential pressure-overclosure law. The O-ring's inner radius is 0.12 mm smaller than the groove bottom. |
| 8 | Licences (GPL tools, redistributing the solver) | **Not answered.** |
| 9 | May the provided files be committed | **Not answered** (R17). |

- **Decisions that follow**:
  - The reference values for validation (#76) are the **full-model** peaks and curves, with
    the partner's Yeoh constants. With them, FEBio 4.13 is within +0.1 % (friction 0.01) and
    −1.5 % (friction 0.05, friction ramped in after seating; from the start it does not
    converge) at the peak, and within 0.23 N of the curve from 1.7 to 4.0 mm of travel
    (`spikes/021-oring-febio/NOTES.md`).
  - The material library needed the Yeoh model to enter the reference case with the
    partner's material. It has it since #93 (R11, REQ-SI-044). The predefined rubber is
    still the provisional Neo-Hooke of R12, which gives peaks 1 to 4 % above the reference.
  - The defaults of #75 apply to the unanswered questions: the team proposes the tolerance
    and states it in the validation spec (#76); no GPL tools and FEBio built from source
    (the mesher decision is #42); the provided files are not committed (R17).
- **Still open with the project partner**: the contact pressure result (4), the tolerance
  (5), the licences (8) and committing the files (9).
