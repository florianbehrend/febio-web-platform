# Quickstart: Mesh Generation

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

Validation guide after implementation. Does not replace tasks.md.

## Prerequisites

- Docker Compose stack (`compose.yaml`) with api + worker. Native Linux arm64 needs the
  Netgen source build (#99, #128); an emulated amd64 container is not supported.
- Signed-in account that owns a setup
- Reference STEP available locally (git-ignored partner CAD)
- ADR-013 remains **proposed** until spec 009 is approved; ADR-014 is the wedge basis

## Happy path (reference case)

1. Create setup, upload O-ring assembly, wait for import.
2. Name parts Housing / Seating / O-Ring; assign Steel / Steel / Rubber; fix Seating;
   move Housing `(0, -4, 0)`; contacts with friction; mesh sizes **1.0 / 0.4 / 0.1 mm**.
3. Confirm readiness `ready`. Poll setup until `geometry_analysis.state === ready`.
4. `POST /api/v1/setups/{id}/mesh` → **202**, state `generating` within 2 s.
5. Poll until `ready` (staging target ≤ 2 min, SC-001).
6. Assert `geometry_analysis.state === ready` and that the stored analysis marks all
   three parts as bodies of revolution, then `kind === sector`, `sector_angle_deg === 3`,
   three part stats, no zero-volume elements, edge lengths ≤ 1.25 × sizes, volume within
   1 % of sector, section-outline nodes within 0.001 mm (REQ-ME-005…007, REQ-ME-016).
7. Open mesh preview glTF; hide Housing and Seating; select O-Ring.
8. Reload page — mesh and stats still present.

## Stale and failure checks

| Step | Expect |
|------|--------|
| Change O-Ring size 0.1 → 0.08 | `out_of_date`, reason names O-Ring |
| Change friction only | still `ready` |
| Estimate over `MESH_ELEMENT_LIMIT` | start refused 422 with parts named |
| Sideways load on an otherwise axisymmetric setup | start refused 422 (REQ-ME-013) |
| Geometry analysis not stored yet | setup shows `geometry_analysis.state === pending`; start refused 422 as analysis-not-ready; one job `geometry_revolution_analysis` runs (REQ-ME-016) |
| Geometry analysis failed | setup shows `failed`; start refused 422 with the stored analysis-failure reason, not "not a body of revolution"; the same start submits `geometry_revolution_analysis` again if none is active |
| Analysis job killed or timed out | setup shows `failed` with a readable reason such as "The geometry analysis did not finish."; a later start retries once |
| Non-owner POST/DELETE | 403 |
| Duplicate setup | copy has no mesh |

## Commands (after code exists)

```bash
cd backend
uv run pytest -m integration -k mesh
uv run lint-imports
# regenerate API description after router work:
uv run python -m febio_platform.app.export_openapi > openapi.json
```

```bash
cd frontend
npm run check
npm run e2e -- --grep mesh
```

Staging SC-001: run the reference generation on the staging VM and record duration in
tasks.md (same style as spec 005 validation notes).
