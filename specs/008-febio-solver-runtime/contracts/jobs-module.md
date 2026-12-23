# Contract: Jobs Module changes (amends spec 001 `contracts/jobs-module.md`)

**Module**: `febio_platform.jobs` | **Requirements**: REQ-SR-020 to REQ-SR-022, REQ-SR-025,
REQ-SR-037, REQ-SR-040 to REQ-SR-042, REQ-SR-050, REQ-SR-074; REQ-BF-040, REQ-BF-043,
REQ-BF-044

The implementation pull request merges these rows into spec 001's contract and adds the
REQ-BF-043 note below (REQ-SR-074).

## Changed and new public functions

| Function | Signature | Behaviour |
| --- | --- | --- |
| `register_job_type` | `(name, params_model, handler, max_runtime_seconds=None, *, queue=DEFAULT_QUEUE, settings=None) -> JobType` | As before; `queue` names the worker queue its jobs run on (REQ-SR-025). |
| `submit_job` | `(job_type, params, *, max_runtime_seconds=None) -> JobView` | As before; a per-run limit replaces the ceiling for this job everywhere it is enforced (REQ-SR-040). `<= 0` or above the ceiling raises `ValueError` naming the allowed range, before any row is written (REQ-SR-041). Without it, the ceiling (REQ-SR-042). Publishes to the job type's queue. |
| `current_job_max_runtime` | `() -> int \| None` | Inside a running handler: the job's `max_runtime_seconds`. Elsewhere `None`. |
| `declare_worker_queue` | `(name: str) -> None` | Records a queue that a worker service consumes, so `check_workers` reports it even if no job type uses it yet. `register_job_type(queue=...)` calls it. |
| `set_worker_facts` | `(facts: Mapping[str, str]) -> None` | Stores facts this worker process reports through the `worker_facts` inspect command. |
| `check_workers` | `(timeout_s: float) -> dict[str, ComponentStatus]` | One entry per queue in use: `worker` for the default queue, `<queue>_worker` for each other declared queue. Waits at most `0.8 × timeout_s`; stops early when every expected worker answered. `version` is set from the worker's `solver_version` fact. |
| `DEFAULT_QUEUE` | `"celery"` | Celery's default queue. |

## Errors

| Name | Change |
| --- | --- |
| `JobHandlerError(message, *, code=JobErrorCode.JOB_ERROR)` | A handler raises it to fail its job with a documented code; `WORKER_LOST` is rejected with `ValueError`. Any other exception fails the job with its `job_error_code` attribute if it has one with a documented value (the solver adapter's exceptions do), else with `job_error`. |
| `JobErrorCode` | `job_error`, `timeout`, `worker_lost`, **`solver_stalled`**, **`solver_killed`** (REQ-SR-037). Visible in `JobView.error.code` and in `openapi.json`. |

## Worker processes

| Service | Command | Consumes |
| --- | --- | --- |
| `worker` | `celery -A febio_platform.app.worker worker --queues=celery --hostname=default@%h` | default queue (geometry import, dummy, all types without `queue`) |
| `solver-worker` | `python -m febio_platform.app.solver_worker` → Celery `-Q solver --concurrency 1 -n solver@%h` | `solver` queue only (REQ-SR-020, 021) |

## Note for spec 001 (amendment to REQ-BF-043)

> Adding a job type requires only a `register_job_type` call, **unless it names a queue other
> than the default: then a worker that consumes that queue must exist** (one more Compose
> service, as `solver-worker` in spec 008). Jobs on a queue that no worker consumes stay
> `queued`.

## Unchanged

Celery settings in `jobs/internal/celery_app.py` (routing is per call, no new setting); the
reconciler; `fail_jobs_of_restarted_worker`; the visibility timeout derived from
`JOB_MAX_RUNTIME_LIMIT_SECONDS`.
