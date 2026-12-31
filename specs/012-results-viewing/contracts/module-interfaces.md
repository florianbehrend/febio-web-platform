# Contract: Module interfaces (viewing results)

**Feature**: [spec.md](../spec.md) | **Plan**: [plan.md](../plan.md)

## Module map

```text
app → results → simulation → simulation_setup → geometry, materials, jobs
         │    ↘ simulation_setup (setup names, SetupSnapshot)
         │    ↘ solver_adapter (read_step_values, read_states)
         └───→ jobs (result_read)
```

The layers contract already places `results` above `simulation` (`backend/pyproject.toml`,
spec 010). Changes:

- AGENTS.md "Module rules": `results` may use `simulation`, `simulation_setup`,
  `solver_adapter` and `jobs` (public surface only). Nothing but `app` imports `results`.
- `results/__init__.py`: the docstring states the purpose and the public API below (it says
  "no behaviour" today).
- The forbidden contract for `febio_platform.results.internal` exists; it stays.

## Public additions on `solver_adapter` (PR 1, PR 5)

Amends the solver adapter contract of spec 001 (REQ-BF-054) and spec 008.

| Symbol | Signature (sketch) | Notes |
|--------|-------------------|-------|
| `SolverAdapter.read_step_values` | `(output_dir: Path, reaction_files: Mapping[str, str], *, max_bytes: int) -> StepValues` | Research R2. `reaction_files` is `{part_id: file name}` as `write_model` returned it. Pure file reading, no process. Stub adapter: reads a JSON file the tests write |
| `SolverAdapter.write_model` (spec 010) | `(model, model_dir) -> dict[str, str]`, was `None` | Returns `{part_id: file name}` for the parts in `outputs.rigid_reaction_forces`; the stub too. Changed in spec 010's pull request that adds `reaction_files` (research R3) |
| `StepValues` (`schemas.py`) | frozen: `times: tuple[float, ...]`, `forces: Mapping[str, tuple[Vec3, ...]]`, `ended_normally: bool` | One entry per converged step, step 0 included; `forces` by part id |
| `OutputUnreadable` | `SolverError` with `code` (`output_missing`, `output_truncated`, `output_malformed`, `step_values_too_large`, `states_too_large`) and a plain `detail` | Never carries file contents |
| `SolverAdapter.read_states` (PR 5) | `(output_dir: Path, *, max_bytes: int) -> StoredStates` | Research R12 |

## Public additions on `simulation` (needed by PR 1)

Amends spec 010's module-interfaces contract. The two new attempt columns belong to spec 010's
tables; they are added in pull request 158 or the next pull request of spec 010 (research R3).

| Symbol | Signature (sketch) | Notes |
|--------|-------------------|-------|
| `simulation_attempt.step2_start_time` | column, double, null for an attempt that was not prepared | REQ-RN-066 already asks for it in the metadata |
| `simulation_attempt.reaction_files` | column, jsonb `{part_id: file name}`, null until the solver input is written | What `write_model` returned: the output file with the reaction force of each rigid part (research R3) |
| `run_output` | `(run_id) -> RunOutput \| None` | Read-only, no lock: derived state, `cancelled`, `retry_pending`, setup id, start time and account, model kind, sector angle, axis, marks, settings, snapshot, `setup_changed_since`, and the last attempt (number, output dir, `force_scale`, `step2_start_time`, `reaction_files`, `travel_reached_mm`, `total_travel_mm`, `sim_time_reached`) |
| `get_run` | existing from spec 010 PR 3 (`(setup_id, run_id, viewer)`) | Access check of REQ-RS-101; a `run_visible(run_id, viewer) -> setup_id \| None` variant for the comparison, which has no setup id |
| `lock_run` | `(session, run_id) -> bool` | Takes the setup row lock that changes of a setup's runs take, then says whether the run still exists (REQ-RS-010) |
| `lock_run_for_change` | `(session, setup_id, run_id, actor) -> None` | As `lock_run`, then the owner check of spec 006; raises the existing not-found and not-owner errors |
| `on_run_final` | `(callback: Callable[[UUID], None]) -> None` | Registers a callback that `simulation` calls after the commit that makes a run final with no retry or repeat pending. Errors in a callback are logged and do not change the run |
| `final_runs` | `(*, ended_after: datetime \| None) -> list[UUID]` | For the sweep: a 24 h window every 60 s, no window once a day (research R6) |

## Public surface of `results`

| Symbol | Notes |
|--------|-------|
| `register()` | Registers the job type `result_read` and the callback `on_run_final`; called by the composition root, like `simulation.register_job_types()` |
| `read_missing(*, all_runs: bool = False)` | Periodic, every 60 s: eligible runs of the last 24 h without a row (R6) and every row with a token set (R7). Once a day with `all_runs=True`: no time window. How it is scheduled is decided by the ADR on periodic calls (R6) |
| `router` | Added with `identity.include_protected` |
| `schemas.py` | `ResultView` (with `can_read_again`, `reading_again`, `last_failure`), `CurveView`, `KeyValues`, `ComparisonView`, `ResultState` |

Internal (`results/internal/`): `reading.py` (rules of R3 to R5, pure), `state.py`
(`result_state`, pure), `compare.py` (pairing and differences, pure), `export.py` (CSV and
report), `chart_svg.py` (PR 4), `repository.py`, `service.py`, `models.py`, `jobs.py`.

## Job type

| Job type | Queue | Params | Handler | Max runtime |
|----------|-------|--------|---------|-------------|
| `result_read` | general | `run_id`, `token`, `trigger` | `run_output` → `read_step_values` (no lock) → curves and key values → `lock_run` → the row's token is the one in the params? store, clear token : store nothing → log `result_read` | 300 s |

A handler never raises for a malformed output: `OutputUnreadable` becomes the result "not
available" (REQ-RS-007). Only an error of the platform itself (database down) fails the job;
`read_missing` then records `reading_lost` (research R7).

## Ownership guard

`readRunResultAgain` is added to `ITEM_WRITE_REQUESTS` in `backend/tests/ownership_requests.py`
(REQ-RS-102, REQ-OW-061). Where spec 014 has landed, its entry is `history=NO_HISTORY`, with the
reason that it changes no input of the setup.
