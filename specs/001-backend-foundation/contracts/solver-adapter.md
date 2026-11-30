# Contract: Solver Adapter Interface

**Module**: `febio_platform.solver_adapter` | **Requirements**: REQ-BF-053, REQ-BF-054, REQ-BF-055

The solver adapter is the only module allowed to call a solver (constitution Principle V).
This feature defines the interface and a stub. The FEBio implementation is a later feature.

## Public surface

Importable from `febio_platform.solver_adapter` (anything under
`febio_platform.solver_adapter.internal` is private):

| Name                 | Kind      | Purpose                                                 |
| -------------------- | --------- | ------------------------------------------------------- |
| `SolverAdapter`      | Protocol  | The interface every solver implementation satisfies.    |
| `SolverInput`        | dataclass | What to solve.                                          |
| `SolverRun`          | dataclass | Handle for a started run.                               |
| `SolverProgress`     | dataclass | Progress snapshot.                                      |
| `SolverResult`       | dataclass | Outcome of a finished run.                              |
| `SolverError`        | exception | Base error for solver failures.                         |
| `StubSolverAdapter`  | class     | Fixed-result implementation for tests (REQ-BF-055).     |
| `get_solver_adapter` | function  | Returns the configured adapter (`stub` in this feature).|

## Operations

All operations are synchronous. They are called from worker job handlers, never from HTTP
request handlers (REQ-BF-030).

| Operation                                             | Behaviour                                                                                                  |
| ----------------------------------------------------- | ---------------------------------------------------------------------------------------------------------- |
| `prepare(model_dir: Path, options: Mapping[str, Any]) -> SolverInput` | Validates the model directory and options and returns a solver-ready input. Raises `SolverError` if invalid. |
| `run(solver_input: SolverInput) -> SolverRun`        | Starts the run in a working directory and returns a handle. May block until completion in the first implementation. |
| `progress(run: SolverRun) -> SolverProgress`          | Returns the latest progress. Callable while running or after completion.                                   |
| `collect_results(run: SolverRun) -> SolverResult`     | Returns output file paths and outcome. Raises `SolverError` if the run is not finished.                    |

## Data shapes

| Type             | Fields                                                                                         |
| ---------------- | ---------------------------------------------------------------------------------------------- |
| `SolverInput`    | `model_dir: Path`, `options: Mapping[str, Any]`                                                |
| `SolverRun`      | `run_id: str`, `work_dir: Path`                                                                |
| `SolverProgress` | `fraction: float` (0–1), `sim_time: float \| None`, `message: str`                            |
| `SolverResult`   | `succeeded: bool`, `output_files: Sequence[Path]`, `log_excerpt: str`                          |

All dataclasses are frozen. Paths are inside a working directory owned by the job.

## Stub behaviour

`StubSolverAdapter`:

- `prepare` accepts any existing directory and returns a `SolverInput`.
- `run` returns immediately with `run_id = "stub-<uuid>"`.
- `progress` always returns `fraction = 1.0`, `message = "stub complete"`.
- `collect_results` returns `succeeded = True`, no output files,
  `log_excerpt = "stub solver: no computation performed"`.

## Rules enforced in CI

- No module outside `febio_platform.solver_adapter` imports
  `febio_platform.solver_adapter.internal` (import-linter, REQ-BF-052).
- No module outside `febio_platform.solver_adapter` uses `subprocess`, `os.system`,
  `os.exec*` or `os.spawn*` (Ruff `banned-api`, REQ-BF-053).
- A type-check test asserts `StubSolverAdapter` satisfies `SolverAdapter`.
