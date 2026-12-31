# Research: FEBio Solver Runtime

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Date**: 2026-12-20

The design decisions of ADR-015 (`docs/adr/ADR-015-febio-solver-image.md`, accepted in #123)
are taken as given. This document turns them into concrete choices for the code, and resolves
what the ADR leaves open. Items marked **verify** are facts about FEBio's output that the
first implementation task checks against the real binary; the design does not depend on the
exact strings, only on where they are configured (one module-level constant each).

## R1. FEBio build stage in the backend Dockerfile

**Decision**: A `febio-build` stage `FROM python:3.13-slim` installs `build-essential`,
`cmake`, `git` and `zlib1g-dev`, clones `https://github.com/febiosoftware/FEBio` at
`ARG FEBIO_TAG=v4.13`, and fails unless `git rev-parse HEAD` equals
`ARG FEBIO_COMMIT=32ae206ff4881dfb54f62296cd1558e58ed9fcc6`. CMake options are the spike's
(`USE_MKL=OFF`, HYPRE, MMG, levmar, NLopt, FFTW off, zlib on, `-DCMAKE_EXE_LINKER_FLAGS=-fopenmp
-DCMAKE_SHARED_LINKER_FLAGS=-fopenmp`). The runtime stage adds `libgomp1` to its apt line
(`zlib1g` is already in the slim base), copies `bin/` and `lib/` to `/opt/febio`, copies
FEBio's `LICENSE` to `/opt/febio/LICENSE`, writes the pinned version to `/opt/febio/VERSION`
(from `ARG FEBIO_VERSION=4.13.0`), and puts `/opt/febio/bin` on `PATH`. The image's `LD_LIBRARY_PATH` holds only Netgen's libraries (ADR-013), not FEBio's: the adapter sets it to `<executable>/../lib` in the solver's own environment only, so the API and the CAD kernel do not load FEBio's libraries (REQ-SR-077, review of #145). The stage is placed before the Python `builder` stage so the
Actions layer cache keeps it while Python dependencies change.
`python:3.13-slim` is Debian trixie with GCC 14, which no longer includes `<algorithm>`
through other headers; FEBio 4.13's `febcode/types.cpp` relies on that, so the stage passes
`-DCMAKE_CXX_FLAGS=-include algorithm -include cstdint` (found when building; the spike used
Ubuntu 24.04 with GCC 13).

**Rationale**: ADR-015 O1/L1; same glibc and libgomp as the runtime. The commit check makes
REQ-SR-002 a build failure. `/opt/febio/VERSION` lets the startup check compare the version
FEBio reports with the pinned one (REQ-SR-054). It is a file in the image, not an environment
variable: a variable would be overridden by `env_file: .env`, and an empty or stale value in a
developer's `.env` would switch the check off or make it fail (review of #143). It is image
metadata, not configuration, so it is not a `Settings` field.

**Alternatives**: copy the spike's Ubuntu-built binary (different glibc); a separate image
(rejected in ADR-015, L2).

**Licence texts (REQ-SR-003)**: FEBio `LICENSE` in `/opt/febio/LICENSE`. libgomp and zlib come
from Debian packages, whose copyright files are in `/usr/share/doc/<package>/copyright` of the
image; the README names both paths.

## R2. Where the FEBio adapter lives and how it is selected

**Decision**: `solver_adapter/internal/febio.py` holds `FebioSolverAdapter`.
`get_solver_adapter(settings)` returns it unconditionally (REQ-SR-016). Tests that want the
stub construct `StubSolverAdapter()` themselves; nothing selects the stub by configuration.
A missing or non-executable binary makes `run` (and the startup check, R10) raise
`SolverNotAvailable(SolverError)` (REQ-SR-017).

**Executable**: `Settings.solver_executable` (`SOLVER_EXECUTABLE`, default `febio4`, resolved
on `PATH`). Unit tests point it at a fake solver script (R14). Like every setting it is listed
in `.env.example` and the configuration contract (AGENTS.md; `test_req_bf_064_example_lists_every_setting`),
with a note that operators leave it at `febio4`.

**Rationale**: one adapter in production removes the "fake results" path the review found.

## R3. Reading FEBio's output

**Decision**:

- FEBio is started as `febio4 -i <model>.feb` in the model directory; it writes
  `<model>.log`, the plot file and the `logfile` data files there. The adapter reads only the
  `.log` file, by offset, so each poll reads new lines only. It reads in pieces of 64 KiB and
  keeps at most 501 characters of a line, not counting blanks at its start (a line ends at
  a line feed, a carriage return or both), so its memory does not grow with the log; the
  latest message is cut and cleaned like a line of the excerpt (REQ-SR-012, issue #159). A
  step whose time the limit may have cut is counted, but its time is not used. A last line
  without a line end is read when the run is stopped or collected, and read again as a whole
  if the log grows afterwards, so a step is never counted twice and a character whose bytes
  arrive in between stays whole (review of #162). One poll reads at most 4 MiB and the next
  carries on, while the last read of a run goes to the end of the log; a lock in the reader
  lets only one thread read at a time, because a stop reads the log while another thread may
  be reporting progress (issue #168). With the limit the reader can be behind the log, and a
  converged step in the unread part would be seen too late; a poll that stopped at the limit
  therefore restarts the stall clock (REQ-SR-034). The price: a run that floods its log
  without converging is found stalled only once the reader has caught up, or stopped by its
  time limit.
- **Total simulation time** is read once in `prepare` from the input file: the sum over
  `Control` (and each `Step`'s `Control`) of `time_steps × step_size`. The input is generated
  by the platform, not uploaded; it is parsed with the standard library's
  `xml.etree.ElementTree` (Python 3.13's bundled expat refuses entity expansion attacks). No
  new dependency.
- **Converged step**: a line matching `converged at time\s*:\s*(<float>)` (verified with
  FEBio 4.13.0: `------- converged at time : 0.2`). The latest value is `sim_time`;
  `fraction = sim_time / total_time`, clamped to 0–1. A failed step prints
  `------- failed to converge at time : 1`, which the pattern does not match.
- **Normal termination**: the line `N O R M A L   T E R M I N A T I O N`; error termination:
  `E R R O R   T E R M I N A T I O N` (spike #21).
- **Version**: the first match of `version\s+(\d+\.\d+(\.\d+)?)` in the banner (verified:
  the banner says `version 4.13.0.32ae206ff`, the match is `4.13.0`). The exit code is 0
  after normal termination and 1 after error termination.
- The log fixtures in `backend/tests/fixtures/febio/` (`smoke_ok.log`, `error.log`) are real
  FEBio 4.13.0 output of the smoke model and of the same cube compressed by 150 %.
- **Log excerpt** (REQ-SR-014): the last 100 non-blank lines of the log, always including
  the final status line or the last error line, read after the process ends. Only the last
  64 KiB are read (enough for 100 lines of 500 ASCII characters; fewer lines of multi-byte
  text, because a job's result is itself limited to 64 KiB), a line is cut to 500
  characters, and control characters other than the tab, U+2028, U+2029 and the bidi
  controls become U+FFFD: the last line reaches
  a job's error message and a log event, and PostgreSQL text does not accept NUL (issue #154).
  The error output (REQ-SR-078) is read the same way from the last 16 KiB.
- **Output files**: every regular file in the run directory except the input, sorted.

**Alternatives**: parse stdout (FEBio prints progress bars with carriage returns; the log is
cleaner); parse the `.xplt` (binary, heavy).

## R4. Running, waiting and stopping

**Decision**: The protocol gains two operations (REQ-SR-076), and `run` no longer blocks:

- `run(solver_input) -> SolverRun` starts the process and returns at once.
- `wait(run, *, on_poll=None, poll_seconds=1.0) -> SolverResult` polls until the process has
  ended: reads new log lines, checks the stall timeout and calls `on_poll(SolverProgress)` on
  every poll. A caller may call `stop(run, StopReason.CANCELLED)` from `on_poll` (spec 010
  cancels a run this way, REQ-RN-034); `wait` then returns the result with that stop reason.
  It wraps the loop in `try/finally`: if the loop is left by any exception (Celery's
  `SoftTimeLimitExceeded`, an error in `on_poll`, worker shutdown), it calls
  `stop(run, StopReason.ABORTED)` before re-raising (REQ-SR-031).
- `started(solver_input)` is a context manager around `run` for callers with their own loop:
  on leaving the block, by any path, it stops the run if it is still active (REQ-SR-031). A
  bare `run` without `wait` or `started` is for tests only; the contract says so.
- **The stall check lives in `progress()`**, which `wait` calls: a caller that polls
  `progress()` itself (spec 010's attempt handler, every 5 s) gets `SolverStalled` from it, and
  the run is already stopped (REQ-SR-034).
- `stop(run, reason) -> None` sends `SIGTERM` to the run's process group, waits up to
  `STOP_GRACE_SECONDS = 10` (well under Celery's 30 s hard-limit margin), then `SIGKILL`.
  Idempotent; records the reason on the run.
- `SolverResult` gains `stop_reason: StopReason | None` and `sim_time: float | None`.
  `StopReason` is `time_limit`, `stall`, `killed`, `cancelled` (the caller stopped it),
  `aborted` (the handler left, including worker shutdown). `succeeded` is true only with normal termination, exit code 0 and no stop reason
  (REQ-SR-013).
- `wait` and `progress` raise `SolverStalled` (REQ-SR-034: message with stall duration and
  `sim_time`); `wait`, `progress` and `collect_results` raise `SolverKilled` (REQ-SR-024); all
  are subclasses of `SolverError`; a run that ends without them
  returns a `SolverResult`, successful or not (bad input is a failed result, not an
  exception: US1 scenario 3).

**Stall timeout**: from `SolverInput.options["stall_timeout_seconds"]` (REQ-SR-043; must be
positive, checked in `prepare`), otherwise `Settings.solver_stall_timeout_seconds` (600). The
clock starts at process start and restarts at every converged step. Elapsed time uses
`time.monotonic()` (edge case: clock changes).

**No projection** (REQ-SR-035): `wait` never compares progress with the time limit.

## R5. Process start, orphans and the memory limit

**Decision**: `subprocess.Popen` with:

- argv `["timeout", "--signal=TERM", "--kill-after=30s", f"{limit}s", executable, "-i", name]`
  where `limit = max_runtime_seconds + 15` (R6); `cwd` = model directory; `start_new_session=True`;
  stdout and stderr to `DEVNULL` (the log file has everything).
- `env`: a minimal copy of the worker's environment plus `OMP_NUM_THREADS=<threads>`
  (REQ-SR-018, `Settings.solver_threads`, default 2) and `OMP_WAIT_POLICY=passive`.
- `preexec_fn` that (a) calls `prctl(PR_SET_PDEATHSIG, SIGTERM)` through `ctypes` (Linux only;
  skipped elsewhere), so `timeout` and through it FEBio end when the pool process dies
  (REQ-SR-036); (b) writes `1000` to `/proc/self/oom_score_adj`, which an unprivileged process
  may raise, so the kernel ends the solver first at the memory limit (REQ-SR-026).
  `oom_score_adj` is inherited by FEBio across `fork` and `exec`. The parent-death signal is
  **not**: `prctl(2)` clears it in the child of a `fork`, and `timeout` forks FEBio. FEBio
  still ends because `timeout`, on receiving `SIGTERM`, passes it on to FEBio and sends
  `SIGKILL` after `--kill-after`. The test of REQ-SR-036 therefore checks that the fake
  `febio4` (the grandchild) is gone, not only `timeout`, so dropping the wrapper would fail it.
- **Left-over sweep** before every start: scan `/proc/<pid>/comm` for `febio4` and `timeout`
  processes of the same user in the container and `SIGKILL` their process groups; log
  `solver_leftover_killed` if any. With concurrency 1 no legitimate run exists at that moment.
- The image's non-root `app` user runs the worker, so FEBio runs without root (REQ-SR-027).

**Rationale**: ADR-015 "Stopping a run". `preexec_fn` is safe here: the prefork pool process
is single-threaded when it starts the run.

**Alternatives**: `process_group=0` (same effect as `start_new_session`, but without the new
session that detaches from the worker's terminal signals); a pid file (stale across container
restarts; `/proc` is the truth).

## R6. Which limit fires first, and how outcomes map to job errors

**Decision**: The job's soft time limit (Celery, `max_runtime_seconds`) fires first and stops
the run through `wait`'s `finally`; the job is `failed` with `timeout` by the jobs module as
today (REQ-SR-030, REQ-BF-040). The `timeout` wrapper is set 15 s later as a backstop for a
pool process that no longer reacts.

**Classifying how the process ended** (review of #143): the return code alone is ambiguous.
`timeout` returns 124 when its limit fired and the child accepted `SIGTERM`, but 137 or −9 both
when `--kill-after` fired and when the child was SIGKILLed from outside, and GNU coreutils
(in `python:3.13-slim`) and uutils differ in which. The adapter therefore decides in this
order:

1. a stop the adapter sent itself (`stop`) → that stop's reason;
2. return code 124 → `TIME_LIMIT` → `SolverTimedOut`;
3. return code 137 or −9, and the elapsed run time (monotonic) ≥ the wrapper's limit →
   `TIME_LIMIT` → `SolverTimedOut`;
4. return code 137 or −9 before that → `KILLED` → `SolverKilled`, message: "the solver was
   killed from outside, most likely because the run needed more memory than the solver
   worker's limit" (REQ-SR-024);
5. anything else → a normal end, judged by REQ-SR-013.

Recorded through `Popen`, as the adapter sees them, with `--signal=TERM --kill-after`, for
GNU coreutils `timeout` 9.7 (the worker image) and uutils `timeout` 0.10 (the Ubuntu 26.04
CI runner):

| Case | GNU 9.7 | uutils 0.10 |
| --- | --- | --- |
| the adapter's own `stop` (`SIGTERM` to the process group) | −15 | 124 |
| limit fired, child obeyed `SIGTERM` | 124 | 124 |
| limit fired, child ignored `SIGTERM` | −9 | 137 |
| child SIGKILLed from outside before the limit | −9 | −9 |
| child ended by another signal (SIGSEGV) | −11 | −11 |

A shell shows −9 as 137 and −15 as 143. So 124 alone does not mean the time limit (rule 1
decides first), and 137 or −9 really is ambiguous, so the elapsed-time rule above decides.
*(Corrected after the review of #156: the first note gave the shell's codes for GNU and left
out uutils.)* The fake solver has one test per case.

**The error code travels with the exception.** The adapter does not import `jobs` (the
layers contract keeps them independent), so its exceptions carry a plain attribute
`job_error_code`, and `run_job` records it (R9). A handler that lets the exception propagate
gets the right code without any mapping, which is what spec 010 assumes ("set by the system",
its research R5):

| Adapter outcome | Exception's `job_error_code` | Job error code |
| --- | --- | --- |
| `SolverResult(succeeded=True)` | — (handler returns) | — |
| `SolverResult(succeeded=False)` | — (the feature decides: spec 010 returns normally as "ended early"; `solver_smoke` raises `JobHandlerError`) | `job_error` if raised |
| `SolverStalled` | `"solver_stalled"` | `solver_stalled` |
| `SolverKilled` | `"solver_killed"` | `solver_killed` |
| `SolverTimedOut` | `"timeout"` | `timeout` |
| other `SolverError` | — | `job_error` |
| Celery soft limit | (jobs module) | `timeout` |
| pool process killed | (jobs module, redelivery) | `worker_lost` |

`app/solver_jobs.py` holds only what the composition root needs (`SOLVER_QUEUE`, the options
from settings and `current_job_max_runtime()`); spec 010's `simulation` module may use both
`jobs` and `solver_adapter` and writes its own handler.

## R7. Queue routing

**Decision**:

- `register_job_type(..., queue: str = DEFAULT_QUEUE)`, `DEFAULT_QUEUE = "celery"` (Celery's
  default, so nothing changes for existing types). `JobType` gets `queue`.
- `submit_job` passes `queue=jt.queue` to `apply_async`.
- `worker` runs `celery ... worker -Q celery -n default@%h`; `solver-worker` runs
  `python -m febio_platform.app.solver_worker` (R10), which starts Celery with
  `-Q solver --concurrency 1 -n solver@%h`.
- The beat task `jobs.reconcile` keeps the default queue.
- `configure_celery` is not changed: no new Celery setting is needed (routing is per call).
  ADR-015 is the ADR that `celery_app.py` requires for the routing change.

**Edge**: a job type on a queue no worker consumes stays `queued` (spec edge case); spec 001
gets the note required by REQ-SR-074.

## R8. Per-run maximum run time

**Decision**: `submit_job(job_type, params, *, max_runtime_seconds: int | None = None)`.
Before any row is written, a value that is `<= 0` or above `jt.max_runtime_seconds` raises
`ValueError("max_runtime_seconds must be between 1 and <ceiling> for job type <name>")`
(REQ-SR-041). The value (or the ceiling) is stored in the existing `job.max_runtime_seconds`
column and passed as `soft_time_limit` / `time_limit`; the reconciler already reads the column
(REQ-SR-040, REQ-SR-042).

Handlers learn their job's limit through a new public function
`jobs.current_job_max_runtime() -> int | None`, backed by a context variable that `run_job`
sets for the handler call. The solver job helper passes it to the adapter as
`options["max_runtime_seconds"]` for the `timeout` wrapper (R6).

**Alternatives**: put the limit into the params (duplicates the column, and a caller could set
a different value in each place).

## R9. Error codes

**Decision**: `JobErrorCode` gains `SOLVER_STALLED = "solver_stalled"` and
`SOLVER_KILLED = "solver_killed"` (REQ-SR-037). `JobHandlerError.__init__(message, *, code=
JobErrorCode.JOB_ERROR)`. `run_job` records, in this order: `exc.code` for a
`JobHandlerError`; else `exc.job_error_code` if the exception has that attribute and its value
is a documented code; else `job_error`. `worker_lost` is never accepted from a handler (a
`JobHandlerError` with it raises `ValueError` at construction; an attribute with it is
ignored): that code means "the runner lost the job".

The jobs module names these codes but never imports the solver adapter: they are part of the
documented error vocabulary, like `timeout`.

**Migration** `0013_job_solver_error_codes.py`: drop and re-create `ck_job_error_code` with
the two new values (downgrade maps them to `job_error` first, then restores the old check).
`openapi.json` is regenerated (REQ-SR-075).

## R10. Startup check, worker facts and health

**Decision**:

- **Entrypoint** `febio_platform/app/solver_worker.py` (`python -m febio_platform.app.solver_worker`):
  loads settings, configures logging, imports the worker signal hooks (below), calls
  `solver_adapter.check_solver(settings)`; on
  `SolverError` logs `solver_check_failed` and exits 1 (Compose restarts it with backoff,
  `restart: unless-stopped`). On success it calls `jobs.set_worker_facts({"solver_version":
  version})` and starts Celery in-process with `app.worker_main([...])`.
- **Worker signal hooks shared with `worker`** (review of #143): the hooks in `app/worker.py`
  move into `app/worker_signals.py`, which both entrypoints import: `setup_logging` (keep our
  logging), `celeryd_init` (configure logging, log startup) and `worker_ready`, which calls
  `fail_jobs_of_restarted_worker(hostname)`. Without it, a solver job left `running` by a
  stopped `solver-worker` would stay `running` until the visibility timeout (about 6 h), since
  the reconciler's ping finds the same hostname alive again (REQ-SR-032, REQ-BF-044).
  `remove_orphan_files` (geometry) stays off the solver worker: `worker_ready` skips it when
  the hostname starts with `solver@` (a worker started without `-n`, `celery@<host>`, still
  cleans up, so nothing changes for a stack that has not been redeployed yet). A unit test checks that the solver worker's
  `worker_ready` fails jobs left `running` under `solver@<host>`.
- **`check_solver`** runs FEBio on the smoke model that ships inside the package
  (`solver_adapter/internal/data/smoke.feb`, also used by CI; REQ-SR-063) in a temporary
  directory under `storage_dir`, with a 60 s limit; it requires normal termination and a
  reported version equal to the content of `/opt/febio/VERSION`. Without that file the
  check fails (`SolverNotAvailable`): a solver whose pinned version cannot be checked is not
  available (REQ-SR-054; review of #145). Returns the version.
- **Worker facts**: `jobs/internal/control.py` registers a Celery inspect command
  `worker_facts` (`celery.worker.control.inspect_command`) that returns
  `{"queues": [...consumed queue names], "facts": {...}}`. `set_worker_facts` stores the dict
  in the worker process. The jobs module passes facts through and knows nothing about them.
- **Expected queues**: `jobs.declare_worker_queue(name)` records a queue that a worker service
  consumes. The composition root declares `solver` (`app/solver_jobs.py::SOLVER_QUEUE`) in the
  API and both worker entrypoints, so `/health` reports the solver worker even before any job
  type uses the queue (on staging, `solver_smoke` is not registered and #45 is not built yet).
  `register_job_type(queue=...)` declares its queue too.
- **`check_workers(timeout_s) -> dict[str, ComponentStatus]`** broadcasts `worker_facts` with
  `limit = 1 + number of declared non-default queues` and `0.8 × timeout_s`, then groups
  replies by queue: key `worker` for the default queue, `<queue>_worker` for others. Each
  status carries `workers` (count) and, for a worker with facts, `version` from
  `facts["solver_version"]`. A queue with no reply is `unavailable` with
  "no worker answered".
- **Health response**: `HealthComponents` gets `solver_worker: ComponentStatus`;
  `ComponentStatus` gets `version: str | None`. Both are informational (REQ-SR-050, 051). The
  health endpoint never starts FEBio (review note on #127): it reports what the worker found at
  startup.
- **Container healthcheck** on `solver-worker`, in shell form so that `$$HOSTNAME` is expanded
  inside the container (as the `db` healthcheck does; in exec form the destination would be the
  literal `solver@$HOSTNAME` and the container would never be healthy):
  `test: ["CMD-SHELL", "celery -A febio_platform.app.worker inspect worker_facts -d solver@$$HOSTNAME --timeout 5"]`,
  interval 120 s, start interval 10 s, start period 90 s (the startup check runs first).
  Each check imports the worker app, about 2 s of CPU and 100 MB inside the solver's limits,
  so it runs every 2 minutes; the start interval (Docker Engine 25 or later) keeps the
  first healthy state, and so `up --wait`, quick (review of #145). A worker whose solver
  failed never answers (it exited), so it is unhealthy (REQ-SR-053, REQ-SR-054).
- **Deployment** (REQ-SR-064): `deploy.sh` already runs `docker compose up --detach --wait`,
  which fails when a service's healthcheck does not pass. No script change; a contract test
  checks that `solver-worker` has a healthcheck in the resolved production configuration.

**Rationale**: answers within the health budget (REQ-SR-052, SC-004/005) and gives US1
scenario 5 its version.

**Alternatives**: start FEBio from the API on each health request (forbidden: only the solver
worker has FEBio's limits, and it is slow); store the version in the database (one more
table for a value the worker can report itself).

## R11. CI smoke path

**Decision**:

- `app/solver_smoke.py` registers the test-only job type `solver_smoke` on the `solver` queue
  (params: `time_steps`, default 5, at most 1,000,000; larger values make the same cube run for
  minutes, for the stopping tests). Its handler copies the packaged smoke model into a fresh run directory under
  `storage_dir/runs/`, runs it with `wait` (R4), reads the reaction force from the
  model's `logfile` output (`cube_rz.txt`, last time block, sum of `Rz` over the top nodes),
  removes the run directory, and returns `{"reaction_force_n", "expected_n": 0.02481,
  "deviation", "solver_version"}`.
- It is registered in the worker and solver worker only when `DUMMY_JOBS_ENABLED` is true
  (local and CI; forced off on staging by `compose.prod.yaml`), like `dummy`.
- A CLI `python -m febio_platform.app.solver_smoke` submits the job, waits up to 120 s and
  prints the result; it exits non-zero with the reason if the job fails or the deviation is
  above 0.5 %. The e2e test runs it with `docker compose exec api ...` and also asserts on the
  JSON (REQ-SR-060 to REQ-SR-062). The README uses the same command (REQ-SR-073, SC-006).
- The fixture lives once, in the package; `spikes/021-oring-febio/smoke/cube.feb` stays as the
  spike's record.

**Rationale**: exercises queue routing, limits and stopping code that a real simulation uses
(ADR-015), with no API change.

**Alternatives**: a dummy-style HTTP endpoint (adds an API operation); `docker compose exec
solver-worker febio4 ...` (skips the adapter and the queue).

## R12. Compose services and limits

**Decision** (`compose.yaml`):

```yaml
solver-worker:
  <<: *backend
  command: ["python", "-m", "febio_platform.app.solver_worker"]
  init: true
  stop_grace_period: 30s
  cpus: ${SOLVER_CPUS:-0}          # 0 = no limit locally (verify Compose semantics)
  mem_limit: ${SOLVER_MEMORY_LIMIT:-4g}
  healthcheck: {test: [...R10...], interval: 30s, timeout: 10s, retries: 3, start_period: 90s}
  depends_on: {migrate: completed_successfully, broker: healthy}
```

`worker` gets `-Q celery -n default@%h`. `deploy/compose.prod.yaml` adds the image override and
`cpus: ${SOLVER_CPUS:-1.5}`, `mem_limit: ${SOLVER_MEMORY_LIMIT:-3g}`, leaving at least 0.5 CPU
and 2 GB for the rest (REQ-SR-071; contract test). `.github/ci/compose.cache*.yaml` get a
`solver-worker` entry with the backend cache.

`SOLVER_CPUS` and `SOLVER_MEMORY_LIMIT` are read by Compose, not by Python, like `IMAGE_TAG`;
they go into `.env.example` and the configuration contract with that note (REQ-SR-070).

**Threads**: `SOLVER_THREADS` default 2 (ADR-015). Task "measure on staging" compares 1 and 2
under the 1.5-CPU quota with the #21 O-ring model and records the result here; the default
changes to 1 if 2 is not faster.

## R13. Logging

`solver_run_started` (job_id from context, run_id, solver_version, threads, stall_timeout,
max_runtime) and `solver_run_finished` (run_id, outcome `succeeded|failed|stalled|killed|
timed_out|aborted|cancelled`, stop_reason, exit_code, run_seconds, sim_time, output_bytes)
(REQ-SR-072), written exactly once per run, however it ended: from `collect_results`, from
`stop`, and when `wait` or `started` is left by an exception (review of #145);
`solver_check_ok` / `solver_check_failed` at worker start; `solver_leftover_killed`. Never the
model or result contents.

## R14. Test strategy

- **Fake solver** (`backend/tests/fakes/fake_febio.py`, executable): writes a FEBio-like log
  (banner with version, converged lines at a configurable pace, then normal or error
  termination); modes: `ok`, `error`, `stall` (stops writing converged lines), `slow`,
  `ignore_term` (ignores `SIGTERM`, to test the `SIGKILL` path), `spawn_child` (starts a
  grandchild, to test process-group cleanup). Unit tests point `Settings.solver_executable` at
  it. This covers REQ-SR-010 to 018, 024, 026 (oom_score_adj value read back), 027, 030 to 036,
  043 on any Linux runner; on macOS, tests that need `prctl` or `/proc` are skipped.
- **Unit** (jobs): queue argument, per-run limit validation, `JobHandlerError` codes,
  `current_job_max_runtime`, `check_workers` grouping (Celery control mocked).
- **Contract**: resolved Compose configuration (solver-worker queue, concurrency, init,
  limits, healthcheck; prod leaves ≥ 0.5 CPU and 2 GB); `.env.example` and the configuration
  contract list the new variables; OpenAPI regenerated; import-linter and banned-api unchanged.
- **Integration** (DB and broker): migration 0013; a job on the `solver` queue is not taken by
  a worker started with `-Q celery`.
- **E2E** (Compose, real FEBio): smoke CLI (REQ-SR-060 to 062); `/health` shows
  `solver_worker` ok with version 4.13.0; stop `solver-worker` → `unavailable`, overall 200;
  a dummy job runs while a long solver job runs (REQ-SR-022); a long run with a 10 s per-run
  limit → `timeout` and no `febio4` in `docker compose top solver-worker` (REQ-SR-030, 033);
  `kill -9` of the pool process during a run → no `febio4` within 60 s, next job runs alone
  (REQ-SR-036). The long run is `solver_smoke` with a large `time_steps` (R11).
- **Measured on staging** (quickstart): SC-003, SC-004, thread comparison, memory of the #21
  model.

Coverage: new Python code is covered by unit tests with the fake solver; the 70 % gate is not
at risk.
