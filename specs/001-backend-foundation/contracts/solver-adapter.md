# Contract: Solver Adapter Interface

**Module**: `febio_platform.solver_adapter` | **Requirements**: REQ-BF-053 to REQ-BF-055;
spec 008: REQ-SR-010 to REQ-SR-019, REQ-SR-024, REQ-SR-026, REQ-SR-027, REQ-SR-030 to
REQ-SR-036, REQ-SR-043, REQ-SR-054, REQ-SR-076; spec 010: REQ-RN-001, REQ-RN-002, REQ-RN-011,
REQ-RN-063, REQ-RN-066

Amended by spec 008 (FEBio solver runtime): the FEBio implementation, `wait`, `started`,
`stop`, `StopReason` and the solver exceptions. Amended by spec 010 (running a simulation,
research R2): the solver-neutral `ModelDescription`, `write_model` and
`SolverResult.max_penetration_mm`, so that only the adapter knows the solver's file formats.
The solver adapter is the only module allowed to call a solver (constitution Principle V).

## Public surface

| Name | Kind | Purpose |
| --- | --- | --- |
| `SolverAdapter` | Protocol | Interface every solver implementation satisfies. |
| `SolverInput`, `SolverRun`, `SolverProgress`, `SolverResult` | dataclasses | See [spec 008 data-model.md](../../008-febio-solver-runtime/data-model.md). `SolverResult.max_penetration_mm: float \| None = None`: largest penetration of a deformable part into a rigid part, where the model asked for the contact gap (spec 010 research R9; filled from #104). `SolverResult.time_steps: int \| None = None`: converged time steps (spec 010 REQ-RN-062). |
| `ModelDescription` and its parts (`schemas.py`) | frozen dataclasses | Solver-neutral model: deformable parts (nodes, element blocks, material in the stored form of spec 003), rigid parts (surface facets, centre of mass, density), surfaces, symmetry planes, fixations, rigid motions, nodal displacements per step, grounded springs, forces, contacts, load curves, steps, `SolverSettings`, `OutputRequests` (spec 010 research R2, R9a). Units mm, N, MPa, s; node indices are 0-based and local to their part. |
| `StopReason` | StrEnum | `time_limit`, `stall`, `killed`, `cancelled`, `aborted`. |
| `SolverError` | exception | Base error. |
| `SolverNotAvailable`, `SolverRunError`, `SolverStalled`, `SolverKilled`, `SolverTimedOut` | exceptions | Subclasses of `SolverError`. `SolverStalled`, `SolverKilled` and `SolverTimedOut` are subclasses of `SolverRunError` and carry `job_error_code` (`solver_stalled`, `solver_killed`, `timeout`), which the jobs module records when a handler lets them propagate, and the run's `exit_code` and `error_output` (REQ-SR-078). |
| `StubSolverAdapter` | class | Fixed-result implementation, **only for tests that construct it** (REQ-SR-016). |
| `get_solver_adapter(settings)` | function | Returns the FEBio adapter, always. |
| `describe_exit(code) -> str` | function | `exit code N`, or the signal by name when a signal ended the run, also behind the `timeout` wrapper's codes 124 (`SIGTERM`) and 137 (`SIGKILL`) (REQ-SR-078). |
| `check_solver(settings) -> str` | function | Runs the packaged smoke model; returns the solver version or raises `SolverNotAvailable` (REQ-SR-054). |
| `smoke_model_path() -> Path` | function | Path of the packaged smoke model (REQ-SR-063). |

## Operations

All synchronous; called from worker job handlers, never from HTTP request handlers.

| Operation | Behaviour |
| --- | --- |
| `write_model(model, model_dir) -> WrittenModel` | Writes the solver input for `model` into `model_dir` (FEBio: `model.feb`, materials converted as spec 003 research R11). Equal descriptions give byte-identical files (REQ-RN-011). Returns `WrittenModel.reaction_files`, `{part_id: file name}` of the reaction force file of each part in `OutputRequests.rigid_reaction_forces`, relative to the output directory, so the output can be read again without building the model again (REQ-RN-066); FEBio names them `rigid_<safe name>.txt`, with `_2`, `_3`, … where two names clash. Raises `SolverError` if the description cannot be written. The stub writes `model.json`, the description as canonical JSON, for handler tests, and returns `rigid_<part_id>.json`. |
| `prepare(model_dir, options) -> SolverInput` | Validates the directory (exactly one `.feb`) and the options, reads the total simulation time. Raises `SolverError` naming the problem; starts nothing (REQ-SR-010, 043). |
| `run(solver_input) -> SolverRun` | Ends left-over solver processes, then starts the solver in its own process group with the configured threads and returns **at once** (REQ-SR-011, 018, 076). The solver gets only `PATH`, `HOME`, `LANG`, `LC_ALL`, `TZ`, `TMPDIR`, `LD_LIBRARY_PATH` (`<executable>/../lib` if it exists) and the OpenMP variables (REQ-SR-077). Raises `SolverNotAvailable` if the binary is missing or not executable (REQ-SR-017). |
| `progress(run) -> SolverProgress` | Simulation time reached, fraction of total time, latest log message (≤ 500 characters, control characters replaced as in the log excerpt; REQ-SR-012). Callable while running and after. Applies the stall timeout: raises `SolverStalled` (run already stopped) for callers with their own loop (REQ-SR-034). |
| `wait(run, *, on_poll=None, poll_seconds=1.0) -> SolverResult` | Blocks until the run ends, calling `on_poll(progress)` on every poll; `on_poll` may call `stop(run, CANCELLED)`. Applies the stall timeout (REQ-SR-034). If left by any exception, stops the run before re-raising (REQ-SR-031). Raises `SolverStalled`, `SolverKilled`, `SolverTimedOut`; otherwise returns the result, successful or not. Never stops a run because of projected progress (REQ-SR-035). |
| `started(solver_input)` | Context manager: `run` on entry; on exit by any path, stops the run if still active (REQ-SR-031). For callers that poll `progress` themselves. |
| `stop(run, reason) -> None` | `SIGTERM` to the process group, `SIGKILL` after 10 s; idempotent (REQ-SR-030 to 033). |
| `collect_results(run) -> SolverResult` | Outcome, output files, log excerpt of at most 100 lines (≤ 500 characters each, from the last 64 KiB of the log, so fewer lines of multi-byte text; REQ-SR-013, 014), exit code and the last ≤ 20 lines of the solver's stderr (≤ 500 characters each, from its last 16 KiB; control characters other than the tab, line and paragraph separators and bidi controls are replaced in both), which goes to `solver-stderr.txt` in the run directory and is not an output file (REQ-SR-078). Raises `SolverError` if the run has not ended (REQ-SR-015). |

## Process guarantees (FEBio adapter)

- Started under `timeout --signal=TERM --kill-after=30s <max_runtime + 15>s`, with
  `start_new_session=True`, parent-death signal `SIGTERM`, `oom_score_adj` 1000,
  `OMP_NUM_THREADS=<threads>`, `OMP_WAIT_POLICY=passive` (research R5).
- Runs as the image's non-root user (REQ-SR-027).
- After `wait` or `stop` returns, no process of the run remains (REQ-SR-033).
- Logs `solver_run_started` and `solver_run_finished` (REQ-SR-072,
  [spec 008 operations.md](../../008-febio-solver-runtime/contracts/operations.md)).

## Use from a job handler

Use `wait`, or `started` around your own polling loop. A bare `run` is for tests only: without
`wait` or `started`, nothing stops the solver when the handler is interrupted.

A handler that solves a model it built calls `write_model`, then `prepare` on the same
directory (spec 010).

## Stub behaviour

As in spec 001 (`prepare` checks the directory exists; `run` returns `stub-<uuid>`;
`progress` returns fraction 1.0 and "stub complete"; `collect_results` returns success with no
output files), plus: `wait` returns the same result as `collect_results`; `stop`
does nothing; `check_solver` is not provided by the stub.

## Rules enforced in CI

- Only `febio_platform.solver_adapter` may start processes (Ruff `banned-api`, REQ-BF-053).
- No module outside it imports `febio_platform.solver_adapter.internal` (import-linter).
- `solver_adapter` and `jobs` stay independent of each other (layers contract); job handlers
  that use both live in `app/` or in a higher feature module (`simulation`, spec 010 / #45).
