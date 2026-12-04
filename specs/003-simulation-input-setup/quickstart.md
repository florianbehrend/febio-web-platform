# Quickstart: Simulation Input Setup

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

How to run the feature and prove that it works. Shapes of requests and responses are in
[contracts/openapi.yaml](contracts/openapi.yaml); stored data is in
[data-model.md](data-model.md).

## Prerequisites

- Docker with Compose, as for spec 001.
- For local test runs: `uv` (backend), Node 26 and npm 11 (frontend).
- The provided model files. They are not in the repository (research R17); copy them
  into the git-ignored folder `backend/tests/fixtures/geometry/reference/`, or use the
  generated stand-ins (`assembly.step` has the same three parts):

  ```bash
  cd backend && uv run python -c "from pathlib import Path; \
  from tests.fixtures.geometry.generate import generate; print(generate(Path('/tmp/febio-models')))"
  ```

## Start

```bash
cp .env.example .env
docker compose up --build
```

| What | URL |
|------|-----|
| App | http://localhost:4200 |
| API docs | http://localhost:8000/api/docs |
| Health | http://localhost:8000/api/v1/health |

## Scenario 1: the reference case in the browser (SC-001, SC-005)

1. Open the app, choose **New setup**, name it "O-ring reference".
2. **Geometry**: upload `CAD_oring_assembly.step`. Expected: "processing" appears at once;
   within a few seconds three parts are listed and shown in 3D.
3. Select each part in the list. Expected: it is highlighted in the preview. Rename the
   parts: the largest ring (21.84 mm wide) → "Housing", the 17.29 mm part → "Seating", the
   1.5 mm high ring → "O-Ring".
4. **Materials**: assign "Steel" to Housing and Seating, "Rubber 50 Shore A" to O-Ring.
5. **Loads**: fix Seating in x, y and z; give Housing a movement of 4.0 mm in −y.
   Expected: both show "held stiff".
6. **Interactions**: add contacts O-Ring–Housing and O-Ring–Seating with friction 0.05.
7. **Mesh**: set Seating 1.0, Housing 0.4, O-Ring 0.1 mm.
8. **Readiness**: expected "Ready for simulation", no findings.
9. Reload the page. Expected: everything is as entered (SC-006).

## Scenario 2: second friction variant by duplication (SC-009)

1. In the setup list, choose **Duplicate** on "O-ring reference". Expected: the copy
   "O-ring reference copy" opens with the same parts and inputs, without an upload. Its
   name can be changed with the edit button beside it.
2. In the copy, change both contacts to friction 0.01.
3. Expected: the copy is ready with 0.01; the original still shows 0.05.

## Scenario 3: files that must be rejected (SC-002, SC-004)

| Upload | Expected |
|--------|----------|
| `CAD_oring_assembly.stp` (699 bytes) | Rejected at once: not a readable STEP file. |
| `CAD_oring_assembly.x_t` | Rejected at once: unsupported format; message names STEP and IGES. |
| `3D-Model-circular.igs` | Accepted, then "failed": some surfaces do not form a closed part. An existing geometry of the setup is kept. |
| `CAD_oring_assembly.iges` | Accepted; three parts. |

## Scenario 4: the same through the API only (SC-008)

```bash
API=http://localhost:8000/api/v1
# Every endpoint needs a session (spec 004); curl keeps the cookie in cookies.txt.
curl -s -c cookies.txt -X POST $API/auth/session -H 'Content-Type: application/json' \
  -d '{"sign_in_name": "anna@example.com", "password": "<your password>"}' > /dev/null
SETUP=$(curl -s -b cookies.txt -X POST $API/setups -H 'Content-Type: application/json' \
  -d '{"name":"api check"}' | jq -r .setup_id)
# The provided model, or any STEP file with three solids.
curl -s -b cookies.txt -X POST "$API/setups/$SETUP/geometry" \
  -F "file=@CAD_oring_assembly.step" | jq .geometry_import.status
# "processing"; repeat the next line until .geometry is not null
curl -s -b cookies.txt $API/setups/$SETUP | jq '{parts: [.parts[].name], ready: .readiness.ready, findings: [.readiness.findings[].code]}'
curl -s -b cookies.txt $API/setups/$SETUP/readiness | jq .ready
```

Expected after import: three parts; `ready: false`; findings `material_missing` (three
times), `fixation_missing`, `drive_missing`, `contacts_missing`, `part_unused` (three times).
Completing the inputs with the endpoints in the contract turns `ready` to `true`.

## Scenario 5: materials (User Story 2)

1. Open **Materials**. Expected: "Steel" and "Rubber 50 Shore A" are listed as predefined
   and cannot be edited.
2. Create a Neo-Hooke material, choose "from Shore A hardness", enter 70. Expected:
   coefficients are filled in and editable; after saving, the label "estimated from
   hardness (70 Shore A)" is shown.
3. Assign it to a part, then edit its C10 in the library. Expected: the part keeps the old
   value and shows "library version has changed" with an update action.

## Automated checks

```bash
cd backend
uv run pytest --cov                 # unit, contract, architecture (coverage ≥ 70 %)
uv run pytest -m integration        # needs DATABASE_URL, BROKER_URL, a writable STORAGE_DIR
uv run pytest -m e2e                # needs `docker compose up`
uv run lint-imports                 # module boundaries, including the OCP rule
uv run python -m febio_platform.app.export_openapi > openapi.json && git diff --exit-code openapi.json

cd ../frontend
npm run check                       # lint, styles, format, types, unit tests, api:check
npm run e2e                         # Playwright, including the reference case and axe
```

The reference case is automated twice: as a backend integration test through the API, and
as a Playwright test through the screens.

## Reset

```bash
docker compose down -v   # also removes uploaded files (volume filedata)
```
