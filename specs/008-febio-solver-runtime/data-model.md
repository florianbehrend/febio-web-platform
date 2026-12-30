# Data Model: FEBio Solver Runtime

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

This feature adds no table. It changes one check constraint, adds in-memory types to the
solver adapter and the jobs module, and a directory layout on the shared file volume.

## Database

### `job` (existing, spec 001 data-model.md)

| Change | Detail |
| --- | --- |
| `ck_job_error_code` | allowed values become `job_error`, `timeout`, `worker_lost`, `solver_stalled`, `solver_killed` (REQ-SR-037) |
| `max_runtime_seconds` | unchanged column; now holds the per-run limit when one was given at submission, else the job type's ceiling (REQ-SR-040, 042) |

Migration `0013_job_solver_error_codes.py`:

- upgrade: drop `ck_job_error_code`, create it with the five values;
- downgrade: `UPDATE job SET error_code = 'job_error' WHERE error_code IN ('solver_stalled',
  'solver_killed')`, then restore the three-value check.

No new column for the queue: the queue is a property of the job type, not of the job.

## Solver adapter types (`febio_platform.solver_adapter`, public)

| Type | Fields / values | Notes |
| --- | --- | --- |
| `SolverInput` | `model_dir: Path`, `options: Mapping[str, Any]`, **new** `input_file: Path`, **new** `total_time: float` | filled by `prepare`; options: `threads`, `stall_timeout_seconds`, `max_runtime_seconds` |
| `SolverRun` | `run_id: str`, `work_dir: Path` | unchanged; the adapter keeps process state in an internal table keyed by `run_id` |
| `SolverProgress` | `fraction: float`, `sim_time: float \| None`, `message: str` (≤ 500 characters, control characters replaced; REQ-SR-012) | unchanged |
| `SolverResult` | `succeeded`, `output_files`, `log_excerpt`, **new** `sim_time: float \| None`, **new** `stop_reason: StopReason \| None`, **new** `solver_version: str \| None`, **new** `exit_code: int \| None`, **new** `error_output: str` (last ≤ 20 non-blank lines of the solver's stderr, ≤ 500 characters each, from its last 16 KiB; REQ-SR-078) | `succeeded` ⇔ normal termination ∧ exit 0 ∧ no stop reason |
| `StopReason` | `time_limit`, `stall`, `killed`, `cancelled`, `aborted` | `StrEnum` |
| `SolverError` | base exception | unchanged |
| `SolverNotAvailable` | `SolverError` | binary missing, not executable, or wrong version (REQ-SR-017, 054) |
| `SolverRunError` | `SolverError`; `exit_code: int \| None`, `error_output: str` | **new**, public base of the three below (REQ-SR-078) |
| `SolverStalled` | `SolverRunError`; `stalled_seconds`, `sim_time`, **new** `exit_code`, `error_output` (REQ-SR-078), `job_error_code = "solver_stalled"` | REQ-SR-034 |
| `SolverKilled` | `SolverRunError`; `sim_time`, **new** `exit_code`, `error_output`, `job_error_code = "solver_killed"` | REQ-SR-024 |
| `SolverTimedOut` | `SolverRunError`; `limit_seconds`, `sim_time`, **new** `exit_code`, `error_output`, `job_error_code = "timeout"` | the backstop of research R6 |

### Option validation (`prepare`)

| Option | Rule | Default |
| --- | --- | --- |
| `threads` | integer ≥ 1 | `Settings.solver_threads` |
| `stall_timeout_seconds` | number > 0, else `SolverError` without starting (REQ-SR-043) | `Settings.solver_stall_timeout_seconds` |
| `max_runtime_seconds` | integer ≥ 1 | `Settings.job_max_runtime_limit_seconds` |
| unknown keys | `SolverError` | — |

### Model directory rules (REQ-SR-010)

- must exist and be a directory created by the platform;
- exactly one `*.feb` file at its top level, else `SolverError` naming the problem;
- the solver's working files stay inside it (REQ-SR-011).

## Run lifecycle (in the adapter)

```text
prepare ──▶ (prepared) ──run──▶ running ──process ends──▶ ended ──collect/wait──▶ SolverResult
                                   │
                                   ├─ no converged step for stall timeout ──stop(stall)──▶ ended → SolverStalled
                                   ├─ caller calls stop(cancelled) ──▶ ended → result with stop_reason cancelled
                                   ├─ handler leaves wait/started (exception) ──stop(aborted)──▶ ended → re-raise
                                   ├─ killed by SIGKILL, no stop recorded ──▶ ended → SolverKilled
                                   └─ timeout wrapper fires ──▶ ended → SolverTimedOut
```

`collect_results` before `ended` raises `SolverError` (REQ-SR-015). `stop` on an ended run does
nothing.

## Jobs module types (`febio_platform.jobs`, public)

| Name | Change |
| --- | --- |
| `JobErrorCode` | + `SOLVER_STALLED`, `SOLVER_KILLED` |
| `JobHandlerError` | + keyword `code: JobErrorCode = JOB_ERROR`; `WORKER_LOST` not allowed |
| `register_job_type` | + keyword `queue: str = DEFAULT_QUEUE` (`"celery"`) |
| `submit_job` | + keyword `max_runtime_seconds: int \| None = None` |
| `current_job_max_runtime()` | new; the running job's limit inside a handler, else `None` |
| `declare_worker_queue(name)` | new; a queue a worker service consumes, reported by `check_workers` |
| `set_worker_facts(facts)` | new; facts a worker reports through `worker_facts` |
| `check_workers(timeout_s)` | returns `dict[str, ComponentStatus]` keyed `worker`, `<queue>_worker` |
| `DEFAULT_QUEUE` | new constant |

## Health (`core.health.ComponentStatus`, `app.health.HealthComponents`)

| Name | Change |
| --- | --- |
| `ComponentStatus` | + `version: str \| None` (omitted when `None`) |
| `HealthComponents` | + `solver_worker: ComponentStatus` |

## Files on the shared volume (`storage_dir`, default `/data`)

```text
/data/
├── runs/
│   ├── <run_id>/           # one directory per run, created by the caller (#45, solver_smoke)
│   │   ├── model.feb
│   │   ├── model.log
│   │   ├── model.xplt
│   │   └── *.txt           # logfile data
│   └── check-<uuid>/       # startup check, removed after the check
└── geometry/ ...           # existing (spec 003)
```

The adapter never builds a path from user input. Removing finished run directories is #45's or
the results feature's job (spec Assumptions); `solver_smoke` and the startup check remove their
own.

## Image layout (backend image)

```text
/opt/febio/
├── bin/febio4
├── lib/*.so
└── LICENSE                  # FEBio, MIT (REQ-SR-003)
/usr/share/doc/libgomp1/copyright, /usr/share/doc/zlib1g/copyright
/opt/febio/VERSION          # pinned version, read by the startup check (REQ-SR-054)
PATH+=/opt/febio/bin; LD_LIBRARY_PATH=/opt/febio/lib only in the solver's own environment
(set by the adapter from <executable>/../lib, REQ-SR-077), not for the image's other services
```
