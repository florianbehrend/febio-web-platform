---

description: "Task list for spec 008, FEBio solver runtime (#43)"
---

# Tasks: FEBio Solver Runtime

**Input**: Design documents from `specs/008-febio-solver-runtime/` (plan approved in #143)

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: Required (constitution Principle II). Every test is written and seen failing before
the code it covers. Test names start with their REQ-ID (`test_req_sr_030_...`). The test for
each requirement is listed in plan.md, "Requirement-to-Test Traceability".

**Organization**: Grouped by user story (spec.md: US1 to US3 are P1, US4 and US5 are P2).
Paths are relative to the repository root. `src/` means `backend/src/febio_platform/`.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: US1 to US5 from spec.md

---

## Phase 1: Setup (FEBio in the image, facts from the real binary)

**Purpose**: Build FEBio once and record the real output that the parser and the outcome rules
depend on (plan step 1, research R1, R3, R6). Needs Docker running.

- [x] T001 Add the `febio-build` stage to `backend/Dockerfile` per research R1: `ARG FEBIO_VERSION=4.13.0`, `ARG FEBIO_COMMIT=32ae206ff4881dfb54f62296cd1558e58ed9fcc6`; clone tag `v4.13`, fail the build if `git rev-parse HEAD` differs from `FEBIO_COMMIT` (REQ-SR-002); build without MKL with `-fopenmp` linker flags; copy `febio4` to `/opt/febio/bin`, its shared libraries to `/opt/febio/lib`, FEBio's `LICENSE` to `/opt/febio/LICENSE`; write `FEBIO_VERSION` to `/opt/febio/VERSION`; install `libgomp1` and `zlib1g` in the runtime stage; set `PATH` and `LD_LIBRARY_PATH`. No `ENV FEBIO_VERSION`. (`LD_LIBRARY_PATH` later moved into the adapter, REQ-SR-077, #146.)
- [x] T002 Commit the team's smoke model as `src/solver_adapter/internal/data/smoke.feb` (one 1 mm hex8 element, neo-Hookean E 2.456 MPa, ν 0.495, 1 % compression, uniaxial stress, `logfile` output `cube_rz.txt` with `Rz` of the top nodes), adapted from the spike's `cube.feb`, with a header comment giving material, size, load and the expected 0.02481 N (REQ-SR-063). Add it as package data in `backend/pyproject.toml` (not needed: hatchling ships every file in the package; the solver worker's startup check reads it in the image).
- [x] T003 Build the image (`docker compose build api`), run `febio4 -i smoke.feb` in it, and save the log as the parser fixture `backend/tests/fixtures/febio/smoke_ok.log`. Write down the exact converged, normal-termination, error-termination and version lines (research R3 **verify** items) as constants in `src/solver_adapter/internal/febio_log.py` (constants only, no parsing yet).
- [x] T004 In the same image, record the return codes of `timeout --signal=TERM --kill-after=2s 1s` around (a) a child that ignores SIGTERM and (b) a child SIGKILLed from outside before the limit. Record them in research R6 (replace "verify") and as constants in `src/solver_adapter/internal/processes.py`.
- [x] T005 [P] Write the fake solver `backend/tests/fakes/fake_febio.py` (executable, `#!/usr/bin/env python3`) per research R14: takes `-i <file>`, writes a log in the format of `smoke_ok.log` next to the input; modes from env var `FAKE_FEBIO_MODE`: `ok`, `error`, `stall`, `slow`, `ignore_term`, `spawn_child`; pace from `FAKE_FEBIO_STEP_SECONDS`. Add a pytest fixture `fake_solver_settings` in `backend/tests/conftest.py` that points `Settings.solver_executable` at it.

**Checkpoint**: the image contains FEBio 4.13.0; the log format and return codes are known.

---

## Phase 2: Foundational (jobs module, settings, adapter types)

**Purpose**: Generic changes every story builds on (plan step 2). No FEBio code yet.

**⚠️ CRITICAL**: No user story work starts before this phase is done.

### Tests first

- [x] T006 [P] Write failing tests in `backend/tests/unit/test_jobs_queue_and_limits.py`: `test_req_sr_025_job_type_queue_used_on_submit` (published with `queue=` of the job type, default `"celery"`), `test_req_sr_040_per_run_limit_used` (row and soft/hard limit use the per-run value), `test_req_sr_041_rejected_without_row` (`0`, `-1`, ceiling + 1 → `ValueError` naming the range, no row written), `test_req_sr_042_ceiling_default`, and a test for `current_job_max_runtime()` (`None` outside a handler, the job's limit inside).
- [x] T007 [P] Write failing tests in `backend/tests/unit/test_jobs_error_codes.py`: `test_req_sr_037_handler_error_code_recorded` (`JobHandlerError(msg, code=SOLVER_STALLED)` → `error.code == "solver_stalled"`); an exception with a documented `job_error_code` attribute is recorded with it; an undocumented attribute value → `job_error`; `JobHandlerError(code=WORKER_LOST)` raises `ValueError`.
- [x] T008 [P] Write failing tests in `backend/tests/unit/test_jobs_worker_facts.py` (Celery control mocked): `declare_worker_queue("solver")` makes `check_workers` return keys `worker` and `solver_worker`; facts from `set_worker_facts({"solver_version": "4.13.0"})` appear as `version`; a missing worker gives `unavailable`, `detail "no worker answered"`; the wait is at most `0.8 × timeout_s` and stops early when every expected worker answered.
- [x] T009 [P] Write the failing integration test `backend/tests/integration/test_migration_0013.py::test_migration_0013`: after upgrade a job row accepts `solver_stalled` and `solver_killed`; downgrade turns them into `job_error` and restores the three-value check.

### Implementation

- [x] T010 Add `solver_threads: int = 2`, `solver_stall_timeout_seconds: float = 600`, `solver_executable: str = "febio4"` to `src/core/config.py` (`Settings`), with validation `solver_threads ≥ 1`, `solver_stall_timeout_seconds > 0`.
- [x] T011 Add `JobErrorCode.SOLVER_STALLED = "solver_stalled"` and `SOLVER_KILLED = "solver_killed"` in `src/jobs/schemas.py`; update the check-constraint values in `src/jobs/internal/models.py`; write `backend/migrations/versions/0013_job_solver_error_codes.py` per data-model.md (upgrade: drop `ck_job_error_code`, recreate with the five values; downgrade: `UPDATE job SET error_code = 'job_error' WHERE error_code IN ('solver_stalled','solver_killed')`, then the three-value check).
- [x] T012 `JobHandlerError(message, *, code=JobErrorCode.JOB_ERROR)` in `src/jobs/internal/errors.py` (rejects `WORKER_LOST` with `ValueError`); in `src/jobs/internal/tasks.py`, `run_job` records `exc.code` for `JobHandlerError`, else a documented `exc.job_error_code`, else `job_error`; it also sets a context variable with the job's `max_runtime_seconds` around the handler call.
- [x] T013 `register_job_type(..., *, queue=DEFAULT_QUEUE)` in `src/jobs/internal/registry.py` (calls `declare_worker_queue(queue)`); `submit_job(job_type, params, *, max_runtime_seconds=None)` in `src/jobs/internal/service.py` validates `1 ≤ m ≤ ceiling` before writing the row (`ValueError` naming the allowed range), stores `m` (or the ceiling), and publishes with `queue=`, `soft_time_limit=m`, `time_limit=m + HARD_LIMIT_EXTRA_SECONDS`.
- [x] T014 New `src/jobs/internal/control.py`: `set_worker_facts(facts)`, the `worker_facts` Celery inspect command (returns stored facts and the worker's queues), `declare_worker_queue(name)`; change `check_workers(timeout_s)` in `src/jobs/internal/service.py` to broadcast `worker_facts`, group answers by node-name prefix (`default@` → `worker`, `<queue>@` → `<queue>_worker`) and return `dict[str, ComponentStatus]`. Update its existing caller in `src/app/health.py` to read `["worker"]` so behaviour is unchanged.
- [x] T015 Export `DEFAULT_QUEUE`, `current_job_max_runtime`, `declare_worker_queue`, `set_worker_facts` from `src/jobs/__init__.py` and update its docstring. Run T006 to T009 green, plus `uv run lint-imports` and `uv run mypy`.
- [x] T016 Add the public types to `src/solver_adapter/__init__.py` per data-model.md: `StopReason` (`time_limit`, `stall`, `killed`, `cancelled`, `aborted`, StrEnum); `SolverInput` gains `input_file: Path`, `total_time: float`; `SolverResult` gains `sim_time`, `stop_reason`, `solver_version`; exceptions `SolverNotAvailable`, `SolverStalled` (`stalled_seconds`, `sim_time`, `job_error_code = "solver_stalled"`), `SolverKilled` (`sim_time`, `job_error_code = "solver_killed"`), `SolverTimedOut` (`limit_seconds`, `sim_time`, `job_error_code = "timeout"`); `SolverAdapter` protocol gains `wait`, `started`, `stop`. Write `test_req_sr_076_protocol_has_wait_and_stop` first in `backend/tests/unit/test_solver_adapter_protocol.py`.
- [x] T017 Give `StubSolverAdapter` in `src/solver_adapter/internal/stub.py` `wait` (same result as `collect_results`), `started` and a no-op `stop`, so existing tests stay green.

**Checkpoint**: jobs can name a queue, a per-run limit and the new codes; adapter types exist.

---

## Phase 3: User Story 1 - Run a FEBio model through the solver adapter (P1) 🎯 MVP

**Goal**: a job handler prepares a model directory, runs FEBio, follows progress and gets
success or failure with a log excerpt (REQ-SR-010 to 019, 027, 072, 076).

**Independent test**: unit tests with the fake solver pass; inside the image the adapter runs
`smoke.feb` to normal termination.

### Tests for User Story 1 ⚠️ write first, see them fail

- [x] T018 [P] [US1] `backend/tests/unit/test_solver_log_parsing.py`: `test_req_sr_012_progress_from_converged_lines` on `fixtures/febio/smoke_ok.log` (sim time, fraction of total time, latest message), normal and error termination detection, version from the banner, total time read from the `.feb` control section.
- [x] T019 [P] [US1] `backend/tests/unit/test_solver_adapter_febio.py` (uses `fake_solver_settings`): `test_req_sr_010_prepare_rejects_missing_none_or_two_inputs` (also rejects unknown option keys and `stall_timeout_seconds ≤ 0`, REQ-SR-043), `test_req_sr_011_run_starts_in_model_dir_with_threads` (cwd is the model dir, `OMP_NUM_THREADS`, `OMP_WAIT_POLICY=passive`), `test_req_sr_013_success_needs_normal_termination_and_exit_0` (both mismatches), `test_req_sr_014_log_excerpt_at_most_100_lines_with_final_status`, `test_req_sr_015_collect_before_end_raises`, `test_req_sr_017_missing_binary_raises_not_available`, `test_req_sr_072_run_events_logged_without_contents` (structlog capture; fields as in contracts/operations.md).
- [x] T020 [P] [US1] `backend/tests/unit/test_solver_adapter_selection.py::test_req_sr_016_configured_adapter_is_febio` (`get_solver_adapter(settings)` returns the FEBio adapter; the stub is used only where a test constructs it).

### Implementation for User Story 1

- [x] T021 [US1] Implement parsing in `src/solver_adapter/internal/febio_log.py`: incremental log reader (reads only new bytes), converged-step and termination detection, version, total time from the input file, excerpt of at most 100 lines that keeps the final status line.
- [x] T022 [US1] Implement `src/solver_adapter/internal/processes.py` start part: `start_solver(cmd, cwd, env)` with `Popen(["timeout", "--signal=TERM", "--kill-after=30s", f"{max_runtime + 15}s", exe, "-i", name], start_new_session=True, preexec_fn=...)`, where `preexec_fn` sets `PR_SET_PDEATHSIG` to SIGTERM via `ctypes` prctl and writes `1000` to `/proc/self/oom_score_adj` (both no-ops off Linux); `stop_group(pgid, grace=10)` sends SIGTERM to the group, then SIGKILL; `sweep_leftovers(exe_name)` finds processes of the executable via `/proc` and kills them, logging `solver_leftover_killed`.
- [x] T023 [US1] Implement `FebioSolverAdapter` in `src/solver_adapter/internal/febio.py`: `prepare` (data-model.md "Option validation" and "Model directory rules"), `run` (sweep, start, return at once; internal run table by `run_id`; log `solver_run_started`), `progress`, `wait(run, *, on_poll=None, poll_seconds=1.0)`, `started(solver_input)` context manager, `stop(run, reason)` (idempotent), `collect_results` (log `solver_run_finished`). Outcome classification exactly as research R6 (own stop → 124 → 137/−9 with elapsed ≥ wrapper limit means time limit → 137/−9 before that means killed → normal end).
- [x] T024 [US1] `get_solver_adapter(settings)` and `smoke_model_path()` in `src/solver_adapter/__init__.py`; update the module docstring. T018 to T020 green; `uv run lint-imports` (only `solver_adapter` starts processes, REQ-SR-019).

**Checkpoint**: the adapter runs models; US1 can be demonstrated with the fake solver and in the image.

---

## Phase 4: User Story 3 - No run outlives its limits (P1)

**Goal**: time limit, failed handler, stopped worker, dead pool process and stall all leave no
solver process; jobs fail with the right code (REQ-SR-024, 026, 030 to 037, 040 to 043).

**Independent test**: the fake-solver tests below pass on Linux (CI); e2e cases in Phase 5.

### Tests for User Story 3 ⚠️ write first, see them fail

- [x] T025 [P] [US3] In `backend/tests/unit/test_solver_adapter_febio.py`: `test_req_sr_030_soft_limit_stops_process_group` (mode `spawn_child` and `ignore_term`; no process left, REQ-SR-033), `test_req_sr_030_wrapper_kill_after_limit_is_time_limit`, `test_req_sr_024_external_sigkill_raises_solver_killed`, `test_req_sr_031_exception_in_wait_stops_run` (exception from `on_poll` and `SoftTimeLimitExceeded`), `test_req_sr_034_stall_stops_run_with_message` (both `wait` and `progress`), `test_req_sr_035_slow_progress_not_stopped`, `test_req_sr_043_per_run_stall_timeout`, cancel via `stop(run, StopReason.CANCELLED)` from `on_poll`.
- [x] T026 [P] [US3] Linux-only tests (skip elsewhere) in the same file: `test_req_sr_026_solver_oom_score_adj_raised`, `test_req_sr_036_parent_death_ends_solver` (kill the parent; assert the grandchild `febio4` stand-in is gone, not only `timeout`), `test_req_sr_036_leftover_swept_before_run`, and the `preexec_fn` safety check `threading.active_count() == 1` at start (plan Risks). **Open:** the threading check is not written yet.

### Implementation for User Story 3

- [x] T027 [US3] Complete the stall check (in `progress()` and `wait`), the `finally` path in `wait`/`started` (`stop(aborted)` then re-raise), and the exceptions with `job_error_code` in `src/solver_adapter/internal/febio.py` until T025 and T026 pass.
- [x] T028 [US3] New `src/app/solver_jobs.py`: `SOLVER_QUEUE = "solver"` and `solver_options(settings)` that builds adapter options from `Settings` and `jobs.current_job_max_runtime()`. Unit test in `backend/tests/unit/test_solver_jobs.py`.

**Checkpoint**: every way a run can end leaves no process and gives the right job error code.

---

## Phase 5: User Story 2 - CI catches a missing or broken solver (P1)

**Goal**: a solver worker runs the smoke model through the queue in CI; CI fails if FEBio is
missing, abnormal or the force is off by more than 0.5 % (REQ-SR-001, 003, 020, 021, 027,
032, 054, 060 to 064).

**Independent test**: `docker compose exec api python -m febio_platform.app.solver_smoke`
exits 0 with a force within 0.5 % of 0.02481 N.

### Tests for User Story 2 ⚠️ write first, see them fail

- [x] T029 [P] [US2] Unit tests: `backend/tests/unit/test_solver_check.py::test_req_sr_054_check_solver_requires_pinned_version` (fake solver; wrong version, missing VERSION file and abnormal end raise `SolverNotAvailable`); `backend/tests/unit/test_solver_smoke.py::test_req_sr_061_smoke_cli_names_reason` (job failed, deviation too large, timeout → non-zero exit and the reason); `test_req_sr_032_solver_worker_ready_fails_left_running_jobs` in `backend/tests/unit/test_worker_signals.py` for both `default@` and `solver@` hostnames, and orphan-file cleanup only on `default@`.
- [x] T030 [P] [US2] Contract tests on the resolved Compose config (`docker compose config --format json`) in `backend/tests/contract/test_solver_compose.py`: `test_req_sr_021_solver_worker_concurrency_1` (and `-Q solver`, `init: true`, `stop_grace_period: 30s`), `test_req_sr_053_solver_worker_healthcheck` (`CMD-SHELL`, `inspect worker_facts -d solver@$HOSTNAME`), `test_req_sr_064_prod_solver_worker_has_healthcheck`, and `worker` gets `-Q celery -n default@%h`.
- [x] T031 [P] [US2] E2E tests in `backend/tests/e2e/test_solver_runtime.py`: `test_req_sr_001_solver_available_in_solver_worker`, `test_req_sr_003_licence_files_in_image` (`/opt/febio/LICENSE`, libgomp and zlib copyright files), `test_req_sr_027_solver_not_root`, `test_req_sr_062_smoke_model_reaction_force` (CLI exit 0, JSON fields `reaction_force_n`, `expected_n`, `deviation`, `solver_version`).

### Implementation for User Story 2

- [x] T032 [US2] `check_solver(settings) -> str` in `src/solver_adapter/internal/febio.py` (exported from `__init__.py`): copy the packaged smoke model into `storage_dir/runs/check-<uuid>/`, run it with `wait` (60 s limit), compare the version with `/opt/febio/VERSION`, remove the directory, log `solver_check_ok` or `solver_check_failed`.
- [x] T033 [US2] Move the Celery signal hooks from `src/app/worker.py` into new `src/app/worker_signals.py` (logging setup, `celeryd_init`, `worker_ready` with `fail_jobs_of_restarted_worker`; `remove_orphan_files` only when the hostname starts with `default@`); import it from both entrypoints.
- [x] T034 [US2] New `src/app/solver_smoke.py`: job type `solver_smoke` (params `time_steps: int = 5`, `1 ≤ time_steps ≤ 100_000`, `queue=SOLVER_QUEUE`), registered only when `DUMMY_JOBS_ENABLED`; handler per research R11 (fresh run directory, `wait`, sum `Rz` from the last block of `cube_rz.txt`, remove the directory, return the result dict); `main()` CLI with `--time-steps` and `--max-runtime`, waits up to 120 s, prints JSON, exits non-zero with the reason if the job failed or the deviation is above 0.5 %. Register it from `src/app/worker.py` too, so the default worker knows the type (it does not consume the queue).
- [x] T035 [US2] New `src/app/solver_worker.py`: `check_solver` (exit 1 on `SolverNotAvailable`), `jobs.set_worker_facts({"solver_version": v})`, `jobs.declare_worker_queue(SOLVER_QUEUE)`, then `app.worker_main(["worker", "-Q", "solver", "--concurrency", "1", "-n", "solver@%h"])`.
- [x] T036 [US2] `compose.yaml`: `worker` command adds `-Q celery -n default@%h`; new `solver-worker` service per contracts/operations.md (backend image, `python -m febio_platform.app.solver_worker`, `init: true`, `stop_grace_period: 30s`, `cpus: ${SOLVER_CPUS:-0}`, `mem_limit: ${SOLVER_MEMORY_LIMIT:-4g}`, healthcheck `["CMD-SHELL", "celery -A febio_platform.app.worker inspect worker_facts -d solver@$$HOSTNAME --timeout 5"]`, interval 30 s, start period 90 s, `filedata` volume). If `cpus: 0` is rejected, omit `cpus` locally (plan Risks).
- [x] T037 [US2] `deploy/compose.prod.yaml` (GHCR image, prod environment, logging, `cpus: ${SOLVER_CPUS:-1.5}`, `mem_limit: ${SOLVER_MEMORY_LIMIT:-3g}`); `.github/ci/compose.cache.yaml` and `compose.cache-write.yaml` (`solver-worker` reads and writes the backend layer cache); `deploy/compose.ci.yaml` if it lists services.
- [x] T038 [US2] `.github/workflows/backend-ci.yml`: run `backend/tests/e2e/test_solver_runtime.py` in the existing e2e job (stack already up). T029 to T031 green locally and in CI.

**Checkpoint**: CI proves FEBio works on every backend change; staging deploy fails without a solver.

---

## Phase 6: User Story 4 - Simulations do not slow down the rest of the platform (P2)

**Goal**: other jobs never wait behind a simulation; the solver worker stays inside its limits
(REQ-SR-020 to 023, 071).

**Independent test**: a dummy job finishes while a long `solver_smoke` job runs.

- [x] T039 [P] [US4] Integration test `backend/tests/integration/test_job_queues.py::test_req_sr_020_default_worker_ignores_solver_queue` (a worker started with `-Q celery` leaves a `solver` job queued).
- [x] T040 [P] [US4] Contract tests in `backend/tests/contract/test_solver_compose.py`: `test_req_sr_023_solver_worker_limits` (local defaults) and `test_req_sr_071_staging_leaves_half_cpu_and_2gb` (prod: 2 vCPU − 1.5 ≥ 0.5, 8 GB − 3 GB − other services' limits ≥ 2 GB).
- [x] T041 [P] [US4] E2E tests in `backend/tests/e2e/test_solver_runtime.py`: `test_req_sr_022_dummy_job_runs_during_solver_job`; `test_req_sr_030_time_limit_leaves_no_process` (`solver_smoke` with large `time_steps`, per-run limit 10 s → `timeout`, no `febio4` in `docker compose top solver-worker`); `test_req_sr_036_killed_pool_process_leaves_no_solver` (`kill -9` of the pool process → no `febio4` within 60 s, the next job runs); `test_req_sr_032_stopping_solver_worker_ends_solver` (job `worker_lost`).
- [x] T042 [US4] Fix whatever T039 to T041 reveal in Compose or `src/app/`; all green.

**Checkpoint**: isolation and limits hold in the real stack.

---

## Phase 7: User Story 5 - Operators see whether simulations can run (P2)

**Goal**: `/health` reports `solver_worker` with the FEBio version, informational only
(REQ-SR-050 to 054, 075).

**Independent test**: `curl /api/v1/health` shows `solver_worker` ok with `version 4.13.0`;
with `solver-worker` stopped it shows `unavailable` and the overall status stays 200.

- [x] T043 [P] [US5] Unit tests `backend/tests/unit/test_health_solver_worker.py`: grouping into `worker` and `solver_worker`, `version` shown, overall 200 when only `solver_worker` is unavailable (REQ-SR-051), response within the 2 s budget with a worker missing (REQ-SR-052).
- [x] T044 [P] [US5] E2E tests: `test_req_sr_054_health_shows_version`, `test_req_sr_051_health_200_with_solver_worker_stopped` in `backend/tests/e2e/test_solver_runtime.py`.
- [x] T045 [US5] `ComponentStatus.version: str | None` (omitted when `None`) in `src/core/health.py`; `HealthComponents.solver_worker` in `src/app/health.py`, filled from `check_workers(...)["solver_worker"]`; the API process calls `declare_worker_queue(SOLVER_QUEUE)` at app creation so the component is always reported.
- [x] T046 [US5] Regenerate `backend/openapi.json` (`uv run python -m febio_platform.app.export_openapi > openapi.json`): new component, `version`, two error codes (REQ-SR-075).

**Checkpoint**: operators see the solver worker and its version.

---

## Phase 8: Polish and documents

- [x] T047 [P] `.env.example`: `SOLVER_THREADS`, `SOLVER_STALL_TIMEOUT_SECONDS`, `SOLVER_CPUS`, `SOLVER_MEMORY_LIMIT`, `SOLVER_EXECUTABLE` with comments; contract test `backend/tests/contract/test_solver_configuration.py::test_req_sr_070_solver_variables_documented`; `test_req_bf_064_example_lists_every_setting` green.
- [x] T048 [P] Spec 001 amendments (REQ-SR-074, 076): copy `contracts/solver-adapter.md` over `specs/001-backend-foundation/contracts/solver-adapter.md` with "Amended by spec 008"; merge the rows of `contracts/jobs-module.md` into spec 001's jobs contract; add the variables and log events to `specs/001-backend-foundation/contracts/configuration-and-logs.md`; REQ-BF-043 note and REQ-BF-014 pointer in `specs/001-backend-foundation/spec.md`.
- [x] T049 [P] README "Solver worker" section (REQ-SR-073): what it runs, its limits and variables, the smoke command, and that every merge to `main` ends a running simulation on staging.
- [ ] T050 Run the full gate in `backend/`: `uv run ruff check . && uv run ruff format --check .`, `uv run mypy`, `uv run lint-imports`, `uv run pytest --cov` (≥ 70 %), integration and e2e; then quickstart L1 to L7. **Done:** lint, format, mypy, import contracts, unit (782 passed), integration (367 passed), solver e2e (10 passed) and the other e2e tests without the proxy. **Open:** quickstart L1 to L7 walkthrough; the full e2e suite runs in CI.
- [ ] T051 Open the pull request from `043-febio-solver-impl` (REQ-IDs in title and body, links to #43, ADR-015, spec 008). After merge: staging measurements quickstart S1 (thread comparison, memory, SC-003, SC-004) and a follow-up for research R12 defaults if needed.

---

## Dependencies & Execution Order

- **Phase 1** first (T001 → T003, T004; T002 and T005 in parallel). T003/T004 need Docker.
- **Phase 2** depends on Phase 1 only for nothing FEBio-specific; it can start in parallel
  with T001 to T004. It blocks all user stories.
- **US1 (Phase 3)** needs Phase 2 and T003, T005.
- **US3 (Phase 4)** needs US1 (same adapter file).
- **US2 (Phase 5)** needs US1, US3 (T028) and T001.
- **US4 (Phase 6)** and **US5 (Phase 7)** need US2 (the solver-worker service); they are
  independent of each other.
- **Phase 8** last; T047 to T049 can be done any time after Phase 2.

### Parallel opportunities

- T002, T005 alongside the image build in T001.
- T006 to T009 (four test files).
- T018 to T020; T025/T026; T029 to T031; T039 to T041; T043/T044; T047 to T049.

## Implementation Strategy

1. **MVP**: Phases 1 to 3, so the adapter runs FEBio. That's the base for spec 010's first
   pull request.
2. Add US3 (safety) and US2 (CI smoke, solver worker). After these three P1 stories the
   feature is safe to deploy.
3. Add US4 and US5, then the documents. One pull request for #43, with commits per phase,
   each naming its REQ-IDs.
