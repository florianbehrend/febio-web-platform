# Contract: Jobs Module Public Interface

**Module**: `febio_platform.jobs` | **Requirements**: REQ-BF-030 to REQ-BF-046; spec 008:
REQ-SR-020 to REQ-SR-022, REQ-SR-025, REQ-SR-037, REQ-SR-040 to REQ-SR-042, REQ-SR-050

Amended by spec 008 (FEBio solver runtime): worker queues, per-run maximum run time, error
codes set by handlers and worker facts.

The jobs module owns job records, the queue and the worker task. Other modules use it only
through this interface. Celery is an internal detail and is never imported outside
`febio_platform.jobs.internal` and the composition root `febio_platform.app`.

## Public surface

| Name                 | Kind      | Purpose                                                                        |
| -------------------- | --------- | ------------------------------------------------------------------------------ |
| `register_job_type`  | function  | Register a job type: `name`, `params_model`, `handler`, `max_runtime_seconds`. Optional keyword `settings` supplies the runtime limits instead of the environment (added by spec 003). Optional keyword `queue` (default `DEFAULT_QUEUE`) names the worker queue its jobs run on (spec 008, REQ-SR-025). |
| `is_job_type_registered` | function | True if a job type with this name is registered; lets an owning module register once (added by spec 003). |
| `submit_job`         | function  | Validate params, create a `queued` job, publish it to its type's queue; returns `JobView`. Optional keyword `max_runtime_seconds` replaces the type's ceiling for this job everywhere it is enforced; `<= 0` or above the ceiling raises `ValueError` naming the allowed range before any row is written (spec 008, REQ-SR-040 to 042). Optional keyword `job_id` uses that id for the new job, so a caller can store it before the job is published. |
| `current_job_max_runtime` | function | Inside a running handler, the job's maximum run time; elsewhere `None` (spec 008). |
| `DEFAULT_QUEUE`      | constant  | `"celery"`, the queue of job types registered without `queue` (spec 008).     |
| `declare_worker_queue` | function | Records a queue a worker service consumes, so `check_workers` reports it even before a job type uses it (spec 008). |
| `set_worker_facts`   | function  | Facts this worker process reports through the `worker_facts` inspect command, such as `solver_version` (spec 008, REQ-SR-054). |
| `get_job`            | function  | Return `JobView` or raise `JobNotFound`.                                       |
| `JobView`            | model     | Read-only job representation (same fields as the API `Job` schema).            |
| `JobStatus`          | enum      | `queued`, `running`, `succeeded`, `failed`.                                    |
| `JobErrorCode`       | enum      | `job_error`, `timeout`, `worker_lost`; spec 008 adds `solver_stalled`, `solver_killed` (REQ-SR-037). |
| `JobNotFound`        | exception | Raised by `get_job`.                                                           |
| `QueueUnavailable`   | exception | Raised by `submit_job` when the broker cannot be reached (row already removed).|
| `UnknownJobType`     | exception | Raised by `submit_job` for an unregistered type.                               |
| `JobHandlerError`    | exception | Handlers raise it (or any exception) to fail a job with a readable message. Keyword `code` (default `job_error`) sets a documented error code; `worker_lost` is rejected with `ValueError` (spec 008). |
| `check_queue`        | function  | Health probe for the broker; returns component status within a timeout.       |
| `check_workers`      | function  | Health probe per worker service: returns `{"worker": ComponentStatus, "<queue>_worker": ...}` for the default and each declared queue, with `version` from the worker's facts; waits at most 80 % of the timeout and stops once each expected worker answered (spec 008, REQ-SR-050 to 052). |
| `router`             | APIRouter | `GET /api/v1/jobs/{job_id}` (always included).                                 |
| `dummy_router`       | APIRouter | `POST /api/v1/jobs/dummy` (included only when `DUMMY_JOBS_ENABLED`).           |
| `celery_app`         | Celery    | Used only by the composition root to start worker and scheduler.              |

## Handler contract

```text
handler(params: <params_model instance>) -> Mapping[str, JSON]
```

- Runs in a worker process, synchronously.
- Returns a JSON-serialisable mapping (≤ 64 KiB once serialised) → job `succeeded`.
- Raises any exception → job `failed`, `error_code = job_error`, `error_message = str(exc)`
  (truncated to 64 KiB). Stack traces go to the log, not to the job record. Spec 008: a
  `JobHandlerError` records its `code`; any other exception with a documented
  `job_error_code` attribute (the solver adapter's exceptions) records that code.
- Exceeds `max_runtime_seconds` → job `failed`, `error_code = timeout`.
- Handlers do not change job status themselves; the jobs module does.

## Guarantees

- `submit_job` returns after the job row is committed and the message is published, or raises
  `QueueUnavailable` after deleting the row. It never runs the handler (REQ-BF-030, REQ-BF-037).
- A job runs to completion at most once, even if its message is delivered more than once
  (REQ-BF-041).
- Status only moves forward; finished jobs never change (REQ-BF-042).
- Every status change produces exactly one `job_status_changed` log entry (REQ-BF-072).
- Adding a job type requires only a `register_job_type` call in the owning module; no change
  to the jobs module (REQ-BF-043), **unless it names a queue other than the default: then a
  worker that consumes that queue must exist** (one more Compose service, as `solver-worker`
  in spec 008). Jobs on a queue that no worker consumes stay `queued`.

## Worker processes (spec 008)

| Service | Command | Consumes |
| --- | --- | --- |
| `worker` | `celery -A febio_platform.app.worker worker --queues=celery --hostname=default@%h` | default queue (geometry import, dummy, all types without `queue`) |
| `solver-worker` | `python -m febio_platform.app.solver_worker` → Celery `--queues solver --concurrency 1 --hostname solver@%h` | `solver` queue only (REQ-SR-020, 021) |
