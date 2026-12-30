# Contract: Backend Module Interfaces

**Requirements**: REQ-SI-090, REQ-BF-050 to REQ-BF-053 (module boundaries), Principle V

This feature fills two reserved modules (`geometry`, `simulation_setup`) and adds one new
module (`materials`). Each module's public surface is its `__init__.py`, `schemas.py` and
`router.py`; everything else is in `internal/` (ADR-006).

## Allowed dependencies

```text
app ──▶ simulation_setup ──▶ geometry ──▶ core
                 │   └──────▶ materials ─▶ core
                 └──────────▶ jobs ──────▶ core
```

- `geometry` and `materials` import no other feature module.
- `simulation_setup` uses `geometry`, `materials` and `jobs` through their public surface
  only.
- Nothing in this feature imports `solver_adapter`; no code starts a process.
- The CAD kernel (`OCP`) is imported only in `geometry/internal/`. An import-linter
  `forbidden` contract enforces this for every other package.

New `materials` module follows the "Adding a module" steps in AGENTS.md: docstring, empty
`internal/__init__.py`, a `forbidden` contract for `materials.internal`, entry in the
layers contract and in `MODULES` of `tests/architecture/test_module_layout.py`. The
independent-modules relation above is added to the layers contract as
`simulation_setup` above `geometry : materials`.

## `febio_platform.materials`

| Name | Signature | Behaviour |
|------|-----------|-----------|
| `list_materials` | `() -> list[MaterialView]` | Predefined first, then by name. |
| `get_material` | `(material_id: UUID) -> MaterialView` | Raises `MaterialNotFound`. |
| `create_material` | `(data: MaterialInput) -> MaterialView` | Raises `MaterialNameTaken`. |
| `update_material` | `(material_id: UUID, data: MaterialInput) -> MaterialView` | Increases `version`. Raises `MaterialNotFound`, `MaterialReadOnly`, `MaterialNameTaken`. |
| `delete_material` | `(material_id: UUID) -> None` | Raises `MaterialNotFound`, `MaterialReadOnly`. |
| `copy_material` | `(material_id: UUID) -> MaterialView` | New user material with a unique name. |
| `material_versions` | `(ids: Collection[UUID]) -> dict[UUID, int]` | Current versions of existing materials; missing IDs are absent. Used for `library_state`. |
| `material_warnings` | `(parameters: MaterialParameters) -> list[str]` | Pure function: the warnings of REQ-SI-108 for these values, in the order of data-model.md; empty for every model but Yeoh. `MaterialView.warnings` and the readiness check (REQ-SI-089) use it. |
| `estimate_neo_hooke_from_shore_a` | `(shore_a: float) -> HardnessEstimate` | Pure function (research R12). Raises `ValueError` outside 30–90. |
| `router` | `APIRouter` | `/api/v1/materials…` |

Schemas (`materials.schemas`): `MaterialModel`, `MaterialInput`, `MaterialView`,
`LinearElasticParameters`, `NeoHookeParameters`, `MooneyRivlinParameters`, `YeohParameters`,
`HardnessEstimate`. `MaterialInput` validates parameters against the model (a Pydantic
discriminated check), so the same rules apply to the API and to internal callers.

## `febio_platform.geometry`

| Name | Signature | Behaviour |
|------|-----------|-----------|
| `GENERIC_IMPORT_ERROR` | `str` | The sentence shown when an import fails for a reason the designer cannot act on. The single source of this text; `simulation_setup` uses it for failed jobs as well. |
| `store_upload` | `(filename: str, stream: BinaryIO, *, session: Session \| None = None) -> GeometryView` | Checks extension, size (exact cap `MAX_UPLOAD_BYTES`) and signature while copying to storage; creates the row with status `processing`. The request body itself is capped earlier, see "Rules". Raises `UnsupportedFormat`, `ContentMismatch`, `FileTooLarge`, `EmptyFile`. Never parses CAD content. With `session`, the row joins the caller's transaction (the upload does this, so the row and `setup.pending_geometry_id` are committed together); if that transaction fails, the caller removes the file with `delete_geometry`. |
| `process_geometry` | `(geometry_id: UUID) -> GeometryView \| None` | Runs in a worker. Reads the file with the kernel and writes `preview.glb.tmp` without a lock; then locks the row, renames the preview, stores the bodies and sets `ready` in one transaction. Returns `None` and removes the folder if the row was deleted meanwhile. On failure sets `failed` with a readable message and raises `GeometryImportError`. Safe to call again on a `ready` geometry (returns it unchanged). Does not run revolution analysis (spec 009, REQ-ME-016). |
| `attach_job` | `(geometry_id: UUID, job_id: UUID) -> None` | Records the import job. |
| `get_geometry` | `(geometry_id: UUID) -> GeometryView` | Includes bodies when `ready`. Raises `GeometryNotFound`. |
| `open_preview` | `(geometry_id: UUID) -> Path` | Path of the preview file. Raises `GeometryNotFound` if missing or not ready. |
| `delete_geometry` | `(geometry_id: UUID) -> None` | Deletes the row (waiting for a worker that is finishing), commits, then removes the folder. Raises `GeometryInUse` if a setup still references it; nothing is removed then. Unknown IDs are ignored. |
| `remove_orphan_files` | `() -> int` | Removes storage folders that have no row and are older than `GEOMETRY_IMPORT_MAX_WAIT_SECONDS`. Called when a worker starts. |
| `export_body_brep` | `(geometry_id: UUID, body_id: UUID, dest: Path) -> None` | Writes one ready solid as BREP for meshing (spec 009). Raises `GeometryNotFound` or `GeometryError`. |
| `export_section_brep` | `(geometry_id, body_id, axis_name, origin, dest) -> None` | Half-plane section BREP of one body (spec 009 sector path). |
| `export_section_breps` | `(geometry_id, cuts, axis_name, origin) -> None` | Section BREPs for several bodies, reading the CAD file once. |
| `load_cad_kernel` | `() -> None` | Loads the CAD kernel into the process. The mesher calls it before it imports Netgen, whose own Open CASCADE would otherwise serve OCP too, which then cannot read or write STEP and IGES (ADR-013, spec 010 T045f). |
| `analyse_revolution` | `(geometry_id: UUID) -> None` | Worker: CAD surface samples (0.05 mm) and 1 % revolved volume; stores per-solid analysis or `analysis_failure_detail`. Does not fail the import. `geometry` does not import `jobs`. |
| `get_revolution_analysis` | `(geometry_id: UUID) -> dict` | Stored analysis only (`state` `pending` / `ready` / `failed`, bodies, job id). Never opens the CAD file. |
| `set_analysis_job_id` | `(geometry_id: UUID, job_id: UUID) -> None` | Records the one active or last analysis job. Does not clear a stored failure reason. |
| `begin_revolution_analysis` | `(geometry_id, *, job_is_active, submit_job) -> UUID \| None` | Locks the geometry row, reuses an active job, otherwise submits one job and stores its id. |
| `record_analysis_failure` | `(geometry_id: UUID, detail: str) -> None` | Stores a readable analysis-failure reason without failing the import. |
| `list_ready_geometries_missing_analysis` | `() -> list[UUID]` | Ready geometries whose analysis is still missing. |
| `project_section_points` | `(section_brep: Path, points) -> list` | Projects points onto a stored section outline (REQ-ME-007). |
| `distances_to_section_outline` | `(section_brep: Path, points) -> list[float]` | Distance of each point to the section outline, in mm. |
| `router` | `APIRouter` | `GET /api/v1/geometries/{geometry_id}/preview` |

Schemas (`geometry.schemas`): `GeometryFormat`, `GeometryStatus`, `GeometryView`,
`BodyView` (id, index, source name, bounding box, volume).

Internal structure (not importable from outside):

| File | Responsibility |
|------|----------------|
| `internal/validation.py` | Extension list, size limit, STEP/IGES signature sniff. |
| `internal/storage.py` | Paths under `STORAGE_DIR`; streaming write with size cap; delete. |
| `internal/cad_kernel.py` | The only file importing `OCP`: read, find or sew solids, measure, triangulate. Returns plain dataclasses and arrays. |
| `internal/glb.py` | Writes binary glTF from arrays. No kernel import. |
| `internal/models.py`, `repository.py`, `service.py` | ORM models, queries, the functions above. |

## `febio_platform.simulation_setup`

| Name | Signature | Behaviour |
|------|-----------|-----------|
| `register_job_types` | `(settings: Settings \| None = None) -> None` | Registers `geometry_import`, `mesh_generation` and `geometry_revolution_analysis`. Called by `app/main.py` and `app/worker.py`; safe to call twice. |
| `submit_missing_revolution_analyses` | `() -> int` | Worker start: submit analysis for ready geometries whose stored result is still missing (REQ-ME-016). |
| `reconcile_pending_mesh_generations` | `() -> int` | Worker start: record a readable failure for pending mesh jobs that died (REQ-ME-022). |
| `get_setup` | `(setup_id: UUID) -> SetupDetail` | Full view with parts, contacts, import state (derived as in data-model.md, "State transitions"), readiness, mesh and `geometry_analysis`. Raises `SetupNotFound`. |
| `evaluate_readiness` | `(setup: SetupDetail) -> ReadinessReport` | Pure and deterministic (REQ-SI-085). The simulation feature calls `get_setup(...).readiness` before submitting a run. |
| `router` | `APIRouter` | `/api/v1/setups…` |

Schemas (`simulation_setup.schemas`): `SetupSummary`, `SetupDetail`, `PartView`,
`MaterialAssignment`, `Fixation`, `Movement`, `Force`, `ContactView`, `GeometryInfo`,
`GeometryImport`, `ReadinessReport`, `Finding`, `FindingCode`, `MeshView`, `MeshPartStats`,
`GeometryAnalysis`.

### Job type `geometry_import`

| Property | Value |
|----------|-------|
| Params | `{ "setup_id": UUID, "geometry_id": UUID }` |
| Handler | `geometry.process_geometry(geometry_id)`, then, with the setup row locked, take the geometry over into the setup (data-model.md, "Import succeeds"). If the setup was deleted or has a newer upload meanwhile, delete the geometry and succeed. After a successful take-over, submit `geometry_revolution_analysis` if analysis is missing (spec 009, REQ-ME-016). |
| Result | `{ "geometry_id": …, "part_count": n }` |
| Failure | `GeometryImportError` is re-raised as `JobHandlerError` with the same readable message; the setup keeps its previous geometry. |
| Idempotence | Running twice for the same geometry leaves one set of parts (the take-over checks `setup.pending_geometry_id == geometry_id`). A second delivery after a worker stopped between "geometry ready" and the take-over completes the take-over. |

## Rules for all three modules

- Endpoints that use the database are `def`, not `async def`, and use
  `core.db.session_scope()`. The upload endpoint is `def` too: it reads from
  `UploadFile.file` (a blocking file object) in FastAPI's thread pool.
- Errors leave routers as `core.errors.ProblemError(status, title, detail)`.
- Every service function that changes a setup starts with `SELECT … FOR UPDATE` on the
  setup row (data-model.md, "Concurrency and consistency"; REQ-SI-096).
- The upload route is registered with the request-body limit middleware of `core`
  (`MAX_UPLOAD_BYTES` + 1 MiB), so an oversized body is refused with 413 while it arrives
  and before the endpoint runs (research R4; REQ-SI-013).
- `setup.geometry_id` and `setup.pending_geometry_id` are foreign keys to `geometry`
  declared by table name; this is the only database-level link between two modules.
- Migrations are added story by story as one chain: `0003_geometry`, `0004_setup`,
  `0005_material` (also seeds the predefined rows), `0006_loads`, `0007_contact`.
- After the routers exist, `backend/openapi.json` is regenerated.
- Two small additions to the jobs module's public surface (spec 001 `jobs-module.md` is
  updated): `is_job_type_registered(name)`, so an owning module can register once, and the
  keyword `settings` of `register_job_type`, so building the app needs no environment.
- `geometry/internal/service.py` imports `cad_kernel` inside `process_geometry`, so the API
  process never loads the CAD kernel.
