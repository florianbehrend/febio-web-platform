# Implementation Plan: FEBio Solver Runtime

**Branch**: `008-febio-solver-runtime` | **Date**: 2026-12-20 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/008-febio-solver-runtime/spec.md` (approved in #127)

**Status**: Approved (florianbehrend, #143)

## Summary

FEBio 4.13 is compiled from a pinned commit into the backend image (ADR-015, accepted in #123)
and run only by a new `solver-worker` Compose service that consumes its own `solver` queue,
one job at a time, inside CPU and memory limits. The solver adapter gets a real FEBio
implementation: `run` starts the solver and returns, `wait` follows the log, applies a stall
timeout and always stops the run when the handler leaves, and `stop` ends the whole process
group. A `timeout` wrapper, a parent-death signal and a left-over sweep make sure no solver
process survives a time limit, a failed job, a dead pool process or a stopped worker. The
jobs module gains a queue per job type, a per-run time limit, two error codes
(`solver_stalled`, `solver_killed`) and worker facts. The solver worker runs FEBio once on the
packaged smoke model at startup and reports the version, which `/health` shows as a separate
`solver_worker` component and the container healthcheck uses, so a staging deployment without
a working solver fails. CI runs the smoke model through a test-only job type and checks the
reaction force against the exact value within 0.5 %.

## Technical Context

**Language/Version**: Python 3.13 (backend); FEBio 4.13.0 (C++, built from source in the
image); YAML (Compose, GitHub Actions).

**Primary Dependencies**: existing FastAPI, Celery, SQLAlchemy, structlog, pydantic-settings.
**New runtime component: FEBio 4.13** (MIT) with `libgomp1` (GPL-3.0 with GCC Runtime Library
Exception) and zlib (zlib licence), decided in ADR-015. Build-only: `build-essential`, `cmake`,
`git`, `zlib1g-dev` in a discarded stage. No new Python or npm package.

**Storage**: PostgreSQL `job` table: one check constraint changed (migration 0013, no new
table). Run directories on the existing `filedata` volume under `/data/runs/`. See
[data-model.md](data-model.md).

**Testing**: pytest unit tests with a fake FEBio executable (stall, error, ignored SIGTERM,
grandchildren); contract tests on the resolved Compose configuration and the configuration
documents; integration tests for queue routing and the migration; e2e tests in Compose with
real FEBio (smoke, timeout, killed pool process, health, imports during a run). Research R14.

**Target Platform**: Linux containers, x86_64 on CI and staging (GCP e2-standard-2, 2 vCPU,
8 GB); arm64 laptops build the same Dockerfile (ADR-015, L1).

**Project Type**: Web application (`backend/` + `frontend/`); this feature touches only the
backend, Compose files and CI.

**Performance Goals**: smoke check under 2 minutes of CI time once the image is built (SC-001);
an import submitted during a simulation starts within 10 s and runs within 20 % of its usual
time (SC-003); `/health` within 0.5 s and sign-in within 1 s during a simulation (SC-004); a
timed-out run fully stopped within 60 s (REQ-SR-030).

**Constraints**: only `solver_adapter` starts processes (REQ-BF-053); `jobs` and
`solver_adapter` stay independent (layers contract); no Celery setting changes beyond what
ADR-015 covers; staging leaves at least 0.5 CPU and 2 GB for other services (REQ-SR-071);
nothing from the project partner in the repository (the smoke model is the team's).

**Scale/Scope**: tens of users, one simulation at a time on staging. About 6 new Python files,
8 changed; 1 migration; 3 Compose files and 2 CI cache files; 1 workflow step; spec 001
contract amendments; README section.

No open NEEDS CLARIFICATION items; FEBio output strings marked **verify** in research R3 are
checked in the first implementation task against the real binary.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle / constraint | Status | How this plan complies |
| --- | --- | --- |
| I. Spec-anchored | PASS | Approved spec 008 with REQ-SR-IDs; every test name starts with its REQ-ID (traceability table below). Spec 001's jobs and solver-adapter contracts, REQ-BF-043 note and configuration contract are amended in the same pull request (REQ-SR-074, 076). |
| II. Test-first | PASS | Tests are written and seen failing before each implementation step (Implementation Order). Reference case: the smoke model against its analytical value 0.02481 N within 0.5 %, stated in REQ-SR-062. The partner reference (#76) is out of scope. Coverage stays above 70 %: new code is covered by unit tests with the fake solver. |
| III. Human-governed AI | PASS | Spec approved (#127), ADR approved (#123); this plan waits for approval. The pull request comes from a branch in this repository and gets Claude Code Review and Copilot. |
| IV. Controlled AI in the product | N/A | No AI feature. |
| V. Modular, swappable | PASS | FEBio only behind `SolverAdapter`; job handlers that combine jobs and the adapter live in `app/`. No module imports another's `internal`. The REST API changes only in `/health` and the error-code enum, both in `openapi.json`. |
| Python backend, TypeScript frontend | PASS | All new code is Python; FEBio is a C++ third-party binary built in the image, like a system library. |
| Everything runs in Docker | PASS | FEBio is built and run inside the backend image; `solver-worker` is a Compose service. |
| Simulations never in a web request | PASS | Solver runs only in `solver-worker` via the job queue; `/health` reports what the worker found at startup and never starts FEBio. |
| Open-source licences allowing commercial use | PASS | FEBio MIT, libgomp GPL-3.0 with runtime exception, zlib licence (ADR-015). Intel MKL deliberately not used. |
| New frameworks need an ADR | PASS | ADR-015 covers FEBio, the image, the worker and the Celery routing change. No new Python library. |
| No secrets in code | PASS | No new secrets; gitleaks unchanged. |

Re-check after Phase 1 design: unchanged, all PASS. The jobs module naming two solver error
codes is not a boundary violation: it adds two values to its own error vocabulary and imports
nothing from `solver_adapter` (research R9).

## Project Structure

### Documentation (this feature)

```text
specs/008-febio-solver-runtime/
├── spec.md
├── plan.md                    # this file
├── research.md                # R1–R14
├── data-model.md              # constraint change, adapter and jobs types, run directories
├── quickstart.md              # local checks L1–L7, staging measurements S1
├── contracts/
│   ├── solver-adapter.md      # target state of spec 001's solver-adapter contract
│   ├── jobs-module.md         # changes to spec 001's jobs-module contract
│   └── operations.md          # health, Compose services, configuration, log events, smoke CLI
├── checklists/
│   └── requirements.md
└── tasks.md                   # /speckit-tasks (not created here)
```

### Source Code (repository root)

```text
backend/
├── Dockerfile                                  # + febio-build stage, /opt/febio, VERSION file (R1)
├── migrations/versions/0013_job_solver_error_codes.py
├── openapi.json                                # regenerated
├── pyproject.toml                              # package data for the smoke model
└── src/febio_platform/
    ├── core/
    │   ├── config.py                           # + solver_threads, solver_stall_timeout_seconds,
    │   │                                       #   solver_executable
    │   └── health.py                           # + ComponentStatus.version
    ├── jobs/
    │   ├── __init__.py                         # + current_job_max_runtime, declare_worker_queue,
    │   │                                       #   set_worker_facts, DEFAULT_QUEUE
    │   ├── schemas.py                          # + JobErrorCode.SOLVER_STALLED / SOLVER_KILLED
    │   └── internal/
    │       ├── registry.py                     # + queue
    │       ├── service.py                      # submit_job(max_runtime_seconds, queue); check_workers per queue
    │       ├── tasks.py                        # JobHandlerError.code; current-job context
    │       ├── errors.py                       # JobHandlerError(code=)
    │       ├── control.py                      # new: worker_facts inspect command, set_worker_facts
    │       └── models.py                       # check constraint values
    ├── solver_adapter/
    │   ├── __init__.py                         # protocol + wait/stop, StopReason, new errors,
    │   │                                       #   get_solver_adapter(settings), check_solver
    │   └── internal/
    │       ├── febio.py                        # new: FebioSolverAdapter (R2–R6)
    │       ├── febio_log.py                    # new: log and input parsing (R3)
    │       ├── processes.py                    # new: start, stop, sweep, prctl, oom_score_adj (R5)
    │       ├── data/smoke.feb                  # new: the team's smoke model (from the spike)
    │       └── stub.py                         # + wait, stop
    └── app/
        ├── health.py                           # + solver_worker component
        ├── worker.py                           # default worker entrypoint; registers solver_smoke if dummy jobs on
        ├── worker_signals.py                   # new: hooks shared by both workers (logging, worker_ready)
        ├── solver_worker.py                    # new: startup check, facts, Celery worker_main (R10)
        ├── solver_jobs.py                      # new: SOLVER_QUEUE, adapter options from settings (R6)
        └── solver_smoke.py                     # new: solver_smoke job type + CLI (R11)
backend/tests/
├── fakes/fake_febio.py                         # new: fake solver executable (R14)
├── unit/test_solver_adapter_febio.py
├── unit/test_solver_log_parsing.py
├── unit/test_jobs_queue_and_limits.py
├── unit/test_jobs_error_codes.py
├── unit/test_health_solver_worker.py
├── contract/test_solver_compose.py             # resolved Compose: services, limits, healthcheck
├── contract/test_solver_configuration.py       # .env.example and configuration contract
├── integration/test_job_queues.py
├── integration/test_migration_0013.py
└── e2e/test_solver_runtime.py
compose.yaml                                    # worker -Q/-n; + solver-worker (R12)
deploy/compose.prod.yaml                        # + solver-worker image, cpus 1.5, 3g
.github/ci/compose.cache.yaml, compose.cache-write.yaml   # + solver-worker
.github/workflows/backend-ci.yml                # e2e step for the solver tests (stack already up)
.env.example                                    # + SOLVER_THREADS, SOLVER_STALL_TIMEOUT_SECONDS,
                                                #   SOLVER_CPUS, SOLVER_MEMORY_LIMIT, SOLVER_EXECUTABLE
specs/001-backend-foundation/contracts/{jobs-module,solver-adapter,configuration-and-logs}.md
specs/001-backend-foundation/spec.md            # REQ-BF-043 note, REQ-BF-014 points to REQ-SR-050
README.md                                       # "Solver worker" section (REQ-SR-073)
```

**Structure Decision**: FEBio-specific code stays in `solver_adapter/internal/`; queue, limit
and error-code mechanics stay generic in `jobs/`. Code that needs both (the solver worker
entrypoint, the solver job helper, the smoke job type) lives in the composition root `app/`,
because the layers contract keeps `jobs` and `solver_adapter` independent. Spec 010's
`simulation` module, which may use both, writes its own attempt handler on top of the same
adapter operations.

## Design Overview

### One simulation job

```text
submit_job("simulation", p, max_runtime_seconds=m)  ── validates m ≤ ceiling ──▶ job row (max_runtime = m)
  └─ apply_async(queue="solver", soft=m, hard=m+30)
        ▼
solver-worker (concurrency 1, cpus/mem limits, init)
  run_job → handler (solver_smoke here; simulation_attempt in spec 010)
     adapter.prepare(dir, {threads, stall_timeout, max_runtime: current_job_max_runtime()})
     adapter.run  ── sweep left-overs ── Popen(timeout m+15 → febio4 -i model.feb)
                    new session · PDEATHSIG=TERM · oom_score_adj=1000 · OMP_NUM_THREADS
     adapter.wait(on_poll) ── poll log ── stall? → stop(stall) → SolverStalled
          (or the caller's own loop inside `with adapter.started(...)`, polling progress)
                  └─ finally: on any exception → stop(aborted); on_poll may stop(cancelled)
  outcome → result | exception with job_error_code → run_job records solver_stalled|solver_killed|timeout
  Celery soft limit at m → SoftTimeLimitExceeded → wait's finally stops FEBio → timeout
```

### Solver worker start and health

```text
solver-worker container: python -m febio_platform.app.solver_worker
  check_solver(): febio4 on packaged smoke.feb (≤ 60 s), version == /opt/febio/VERSION?
     no  → log solver_check_failed, exit 1 → never answers → unhealthy, /health unavailable
     yes → set_worker_facts({solver_version}) → Celery -Q solver -c 1 -n solver@%h
/health → check_workers: broadcast worker_facts (limit 2, 0.8 s)
            default@… → components.worker ; solver@… → components.solver_worker {version}
compose healthcheck → celery inspect worker_facts -d solver@$HOSTNAME
deploy.sh → up --wait → fails if solver-worker is not healthy (REQ-SR-064)
```

## Requirement-to-Test Traceability

Test names start with the REQ-ID (`test_req_sr_030_...`). "fake" = unit test with the fake
solver; "e2e" = `tests/e2e/test_solver_runtime.py`.

| Requirement | Test |
| --- | --- |
| REQ-SR-001 | e2e `test_req_sr_001_solver_available_in_solver_worker`; CI and staging run the same image build |
| REQ-SR-002 | Dockerfile commit check (build fails; checked once by hand in the PR with a wrong commit) |
| REQ-SR-003 | e2e `test_req_sr_003_licence_files_in_image` |
| REQ-SR-004 | ADR-015 licence record (review) |
| REQ-SR-010 | fake `test_req_sr_010_prepare_rejects_missing_none_or_two_inputs` |
| REQ-SR-011, 018 | fake `test_req_sr_011_run_starts_in_model_dir_with_threads` |
| REQ-SR-012 | `test_solver_log_parsing.py::test_req_sr_012_progress_from_converged_lines` |
| REQ-SR-013 | fake `test_req_sr_013_success_needs_normal_termination_and_exit_0` (both mismatches) |
| REQ-SR-014 | fake `test_req_sr_014_log_excerpt_at_most_100_lines_with_final_status` |
| REQ-SR-015 | fake `test_req_sr_015_collect_before_end_raises` |
| REQ-SR-016 | unit `test_req_sr_016_configured_adapter_is_febio` |
| REQ-SR-017 | fake `test_req_sr_017_missing_binary_raises_not_available` |
| REQ-SR-019 | existing banned-api and import-linter checks |
| REQ-SR-020, 021, 025 | `test_jobs_queue_and_limits.py::test_req_sr_025_job_type_queue_used_on_submit`; integration `test_req_sr_020_default_worker_ignores_solver_queue`; contract `test_req_sr_021_solver_worker_concurrency_1` |
| REQ-SR-022 | e2e `test_req_sr_022_dummy_job_runs_during_solver_job` |
| REQ-SR-023, 071 | contract `test_req_sr_023_solver_worker_limits`, `test_req_sr_071_staging_leaves_half_cpu_and_2gb` |
| REQ-SR-024 | fake `test_req_sr_024_external_sigkill_raises_solver_killed` (before the wrapper limit) and `test_req_sr_030_wrapper_kill_after_limit_is_time_limit` (after it); `test_jobs_error_codes.py` (`job_error_code` recorded) |
| REQ-SR-026 | fake `test_req_sr_026_solver_oom_score_adj_raised` (Linux) |
| REQ-SR-027 | e2e `test_req_sr_027_solver_not_root` |
| REQ-SR-030, 033 | fake `test_req_sr_030_soft_limit_stops_process_group` (incl. grandchild, ignored SIGTERM); e2e `test_req_sr_030_time_limit_leaves_no_process` |
| REQ-SR-031 | fake `test_req_sr_031_exception_in_wait_stops_run` |
| REQ-SR-032 | e2e `test_req_sr_032_stopping_solver_worker_ends_solver` (job `worker_lost`); unit `test_req_sr_032_solver_worker_ready_fails_left_running_jobs` |
| REQ-SR-034 | fake `test_req_sr_034_stall_stops_run_with_message` |
| REQ-SR-035 | fake `test_req_sr_035_slow_progress_not_stopped` |
| REQ-SR-036 | fake `test_req_sr_036_parent_death_ends_solver` (Linux; asserts the grandchild `febio4` is gone, not only `timeout`); fake `test_req_sr_036_leftover_swept_before_run`; e2e `test_req_sr_036_killed_pool_process_leaves_no_solver` |
| REQ-SR-037 | `test_jobs_error_codes.py::test_req_sr_037_handler_error_code_recorded`; integration `test_migration_0013` |
| REQ-SR-040, 041, 042 | `test_jobs_queue_and_limits.py::test_req_sr_040_per_run_limit_used`, `..._041_rejected_without_row`, `..._042_ceiling_default` |
| REQ-SR-043 | fake `test_req_sr_043_per_run_stall_timeout` |
| REQ-SR-050, 051, 052 | `test_health_solver_worker.py` (grouping, overall 200 without solver worker, time budget); e2e `test_req_sr_051_health_200_with_solver_worker_stopped` |
| REQ-SR-053, 054 | unit `test_req_sr_054_check_solver_requires_pinned_version` (fake); contract `test_req_sr_053_solver_worker_healthcheck` (asserts `CMD-SHELL`); e2e `test_req_sr_054_health_shows_version` |
| REQ-SR-060, 061, 062 | e2e `test_req_sr_062_smoke_model_reaction_force` (CLI exit code, JSON); fake `test_req_sr_061_smoke_cli_names_reason` |
| REQ-SR-063 | review: `solver_adapter/internal/data/smoke.feb` header comment documents material, size, load, expected value |
| REQ-SR-064 | contract `test_req_sr_064_prod_solver_worker_has_healthcheck` (`up --wait` fails on unhealthy) |
| REQ-SR-070 | contract `test_req_sr_070_solver_variables_documented`; existing `test_req_bf_064_example_lists_every_setting` |
| REQ-SR-072 | fake `test_req_sr_072_run_events_logged_without_contents` |
| REQ-SR-073 | README review; quickstart L2 by a second team member (SC-006) |
| REQ-SR-074, 076 | review of spec 001 contract diffs; `test_req_sr_076_protocol_has_wait_and_stop` |
| REQ-SR-075 | existing OpenAPI drift check in CI |

## Implementation Order (input for `/speckit-tasks`)

1. **Verify FEBio's output** (R3): build the image's FEBio stage, run `smoke.feb`, record the
   exact converged, termination and version lines in `febio_log.py` constants and in a log
   fixture for the parser tests. Record the image's `timeout` return codes when its limit
   fires with `--kill-after` and when the child is SIGKILLed from outside (R6).
2. **Tests first** for the jobs changes (queue, per-run limit, error codes, worker facts,
   `check_workers`), then implement them, plus migration 0013 and `openapi.json`.
3. **Fake solver and adapter tests** (R14), then `febio_log.py`, `processes.py`, `febio.py`,
   protocol changes, stub `wait`/`stop`, `check_solver`.
4. **Dockerfile** FEBio stage (R1); e2e `test_req_sr_001/003` pass locally.
5. **App layer**: `solver_jobs.py`, `solver_smoke.py` (job type + CLI), `solver_worker.py`,
   health component; unit tests pass.
6. **Compose**: `worker` queue and name, `solver-worker`, prod override, CI cache files;
   contract tests pass; full e2e suite in CI.
7. **Documents**: `.env.example`, spec 001 contracts and REQ-BF-043 note, README section.
8. **Staging** (quickstart S1) after merge: thread comparison, memory, SC-003, SC-004; update
   research R12 and defaults in a follow-up if needed.

## Risks

- **FEBio's log lines differ from the spike's notes** → step 1 fixes the constants before any
  parser code; the parser has one constant per line type.
- **Cold image build gets several minutes slower** on CI when the layer cache misses; the
  FEBio stage depends only on its two ARGs, so it rebuilds only on version changes.
- **`preexec_fn` and threads**: if a future change makes the pool process multi-threaded,
  `preexec_fn` becomes unsafe. Mitigation: a unit test asserts `threading.active_count() == 1`
  where the run starts in the worker; fallback is `process_group=0` plus the sweep.
- **Compose `cpus: 0` semantics** (no limit) to be confirmed; fallback: omit `cpus` locally and
  set it only in the prod override.
- **OOM victim selection** can still hit the pool process (e.g. a memory spike in Python);
  the job then ends `worker_lost`, which the spec accepts (US4 scenario 4).
- **Health budget**: `check_workers` broadcasts with `limit=2`; with one worker missing it waits
  0.8 s, still inside REQ-SR-052's 2 s and SC-004's 0.5 s only when both answer. If SC-004
  fails on staging with a worker missing, that is outside SC-004's scenario (a simulation
  running means the solver worker answers).
- **Every merge to `main` ends a running simulation** on staging (accepted limit, spec
  Assumptions); the README says so.

## Coordination with spec 010 (simulation run, #45)

Spec 010's plan (merged in #135) builds on this one. Checked against it on 2026-12-23:

- **Its attempt handler polls `progress()` every 5 s** and checks for cancellation itself.
  So the stall check sits in `progress()` as well as in `wait`, and `started()` gives that
  loop the "stop when the handler leaves" guarantee (research R4). Spec 010 should wrap its
  loop in `with adapter.started(...)`, or use `wait(on_poll=...)`, and cancel with
  `stop(run, StopReason.CANCELLED)`.
- **It expects `timeout`, `solver_killed` and `solver_stalled` to be set "by the system".**
  The adapter's exceptions carry `job_error_code`, and `run_job` records it, so a handler that
  lets them propagate gets the right code (research R6, R9).
- **It adds `write_model` and `SolverResult.max_penetration_mm`** to the protocol in its first
  pull request. That doesn't conflict with this plan, but the two pull requests touch the same
  protocol and contract file, and whichever merges second rebases.
- **It uses `submit_job(..., max_runtime_seconds=)`** with per-run defaults up to 21,600 s, which
  is the solver job type's ceiling and `JOB_MAX_RUNTIME_LIMIT_SECONDS` (research R8).

## Complexity Tracking

No constitution violations to justify.
