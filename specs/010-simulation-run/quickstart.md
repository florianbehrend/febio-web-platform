# Quickstart: Running a Simulation

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

Validation guide for the finished feature. Commands run from the repository root unless noted.

## Prerequisites

- Specs 008 (solver worker) and 009 (mesh generation) implemented on `main`.
- The local stack with the solver worker: `docker compose up -d --build --wait`.
- An account (`docker compose exec api python -m febio_platform.app.accounts create …`).
- The reference case set up as in spec 003 (local, git-ignored files of the project partner),
  with a ready mesh (spec 009 quickstart).

## Automated checks

```bash
cd backend
uv run lint-imports                       # simulation layer and internal contract
uv run pytest tests/unit -k req_rn        # model description, settings, state derivation
uv run pytest -m integration -k req_rn    # API, ownership guard, duplicates, cancel
uv run pytest -m "integration and solver" -k req_rn_002   # material checks (research R11)
uv run pytest -m e2e -k req_rn            # reference case end to end (slow)
cd ../frontend && npx playwright test run-step   # screens and axe
```

## Manual scenarios

| # | Do | Expect | Requirements |
|---|----|--------|--------------|
| 1 | Open the reference setup, go to **Run**, press "Check and start" | Dialog without warnings for the reference case, model "3° sector" | REQ-RN-020, REQ-RN-022 |
| 2 | Start the run, leave the page, come back | Run shows waiting → running with travel in mm → finished, within 15 min on staging | REQ-RN-025, REQ-RN-053, SC-002 |
| 3 | Read the run's metadata through `GET /api/v1/setups/{setupId}/runs/{runId}` | `validated: true`, `max_penetration_mm` set, output files listed | REQ-RN-063 |
| 4 | Start the same setup again without changes | Refused, message links to run 1 | REQ-RN-024 |
| 5 | Change the friction to 0.05, start again | New run; run 1 shows "setup changed since" | REQ-RN-033 |
| 6 | Cancel a running run | "cancelled"; `docker compose exec solver-worker ps` shows no FEBio process | REQ-RN-034, REQ-SR-033 |
| 7a | Run the second example model through "Check and start" | Dialog warns about the housing's corner (lead-in too small); run ends "finished" on attempt 1 with mark "settings changed, not validated" | REQ-RN-021, REQ-RN-042, SC-004 |
| 7b | Run the second example model with default settings (`uv run pytest -m "integration and solver" -k req_rn_040_second_model`, in the backend image) | Attempt 1 stops, run shows "retrying", ends "finished" with mark "settings changed, not validated" | REQ-RN-040 to REQ-RN-042, SC-004 |
| 8 | Force a second failure (e.g. a largest step of 0.1 mm on the second model via rerun) | "incomplete" with travel, reason, log; change-settings form with three fields | REQ-RN-043, REQ-RN-044 |
| 9 | As another user, open the setup | Runs visible, no buttons; API write calls give 403 | REQ-RN-050 |
| 10 | Start a run of a full 3D case with the default configuration | Refused: "this geometry cannot be simulated yet" | REQ-RN-016 |
| 11 | Set `SIMULATION_FULL3D_ENABLED=true`, restart, start a full 3D case whose parts do not touch | Dialog shows the full 3D warning with the configured maximum | REQ-RN-023, REQ-RN-059 |
| 12 | Give the moving part of the reference case a movement of (1, -4, 0) mm and start a run | Refused before the dialog: "The movement of Housing is not along the axis" | REQ-RN-017 |
| 13 | Give the moving part of the reference case a force of (0, -12, 0) N as well and start a run | Refused before the dialog: "The force on Housing cannot act, because the part has a prescribed movement" | REQ-RN-018 |

## Reference results (Principle II)

Record the peak force of scenario 2 for friction 0.01 and 0.05 against 3.893 N and 5.177 N
(within 5 %), with the commit, the machine and the run time, in `tasks.md` of this feature.
