# Quickstart: Viewing Results

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

How to check each pull request end to end. Operations and fields are in
[contracts/rest-api.md](contracts/rest-api.md); screens in
[contracts/ui-screens.md](contracts/ui-screens.md).

## Prerequisites

- Local stack: `docker compose up -d --build --wait`, with the solver worker of spec 008.
- An account (`python -m febio_platform.app.accounts create …`), signed in in the browser
  and with a session cookie for `curl`.
- The reference setup of spec 003 (O-ring, housing moving 4.0 mm) with a mesh (spec 009), and
  a duplicate of it with the friction of both contacts set to 0.05.
- The gates: `cd backend && uv run ruff check . && uv run mypy && uv run lint-imports &&
  uv run pytest --cov`, `uv run pytest -m integration`, `cd frontend && npm run check`.

## PR 1: reading and the API

1. `uv run pytest -k "req_rs_110"`: the stored outputs (sector, sector 1° off its axis, full
   3D) give their known curves and key values within 1e-9 (REQ-RS-110).
2. `uv run pytest -k "req_rs_005 or req_rs_007"`: the malformed outputs (missing, cut off,
   wrong numbers, too large) give "not available" with a reason (SC-007).
3. Start a run of the reference setup. While it runs, `GET …/runs/{runId}/result` answers
   `no_result` / `not_ended`. Within 30 s after it ends the answer is `available`, with one
   curve from travel 0 to 4.0 mm, the peak and the force at the end (SC-003), and
   `model.statement` names the sector angle.
4. `POST …/result/read` as the owner: 202, `reading_again` true, then the same numbers again
   (US1 scenario 6). As another account: 403. Twice at once: one `result_read` log event.
5. Cancel a second run after part of the travel: `no_result` / `cancelled`.
6. Delete a run while its result is read: no row is left, and the log says
   `stored_nothing`.

## PR 2: result screen and curve export

1. Open the finished run's result: chart, key values, model line, marks (US1).
2. Open an incomplete run (a run with a time limit low enough to stop at about 2.9 mm): the
   curve ends there, the band "not computed" runs to 4.0 mm, no "peak force" anywhere (US2).
3. Keyboard only: reach the chart, move along points, open the table (US5). Both themes, axe
   with 0 violations (SC-006).
4. "Export curve": open the file in a spreadsheet; every row equals the API's points
   (SC-008). Rename the setup to `=1+1` first: it shows as text (REQ-RS-073).

## PR 3: comparison

1. Add the reference run and the run of the duplicate to the comparison bar and compare
   (US3). The chart shows both curves, the table their differences, and "What differs" names
   only the friction of both contacts (scenario 8).
2. Make the second run the reference: the address changes and the differences turn round.
3. Add an incomplete run: its values stand side by side with the reference, without a
   difference (REQ-RS-064). Try a fifth run: refused.
4. Copy the link, open it as another account: the same comparison. Delete one run and reload:
   "One run no longer exists."
5. "Export comparison": one file with a `Run` column.

## PR 4: report

1. "Export report" of the finished run, disconnect from the network, open the file: inputs,
   model, marks, key values, chart; it prints on A4 (US7).
2. Rename a part to `<script>alert(1)</script>`: it shows as text (REQ-RS-073).

## PR 5: 3D view (stretch goal)

1. Open the 3D view of the finished run: the deformed sector at the last state; move the
   slider to 2.4 mm; switch to von Mises stress; min / max as text (US6).
2. A run whose plot file is over `RESULTS_MAX_STATES_BYTES`: "no 3D result", the curve still
   shown.
