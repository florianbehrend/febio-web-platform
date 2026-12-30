# Contract: Health, Compose services, configuration and log events

**Requirements**: REQ-SR-001 to REQ-SR-004, REQ-SR-023, REQ-SR-050 to REQ-SR-054,
REQ-SR-060 to REQ-SR-064, REQ-SR-070 to REQ-SR-075

## `GET /api/v1/health` (operation `getHealth`, public)

New component `solver_worker`; new optional field `version`. Overall status still depends on
backend, database and queue only (REQ-BF-015, REQ-SR-051).

```json
{
  "status": "ok",
  "components": {
    "backend": {"status": "ok"},
    "database": {"status": "ok"},
    "queue": {"status": "ok"},
    "worker": {"status": "ok", "workers": 1},
    "solver_worker": {"status": "ok", "workers": 1, "version": "4.13.0"}
  },
  "checked_at": "2026-12-20T12:00:00Z"
}
```

| Situation | `solver_worker` | HTTP |
| --- | --- | --- |
| solver worker answered, solver started at worker start | `ok`, `version` | 200 |
| solver worker down, or its solver failed at start (worker exited) | `unavailable`, `detail: "no worker answered"` | 200 if backend, database, queue ok |
| broker unreachable | `unavailable` (like `worker`) | 503 (queue) |

Answers within 2 s in all cases (REQ-SR-052); it never starts the solver. `openapi.json` is
regenerated (REQ-SR-075).

## Compose services

| Service | Change |
| --- | --- |
| `worker` | command gets `--queues=celery --hostname=default@%h` |
| `solver-worker` (new) | backend image; `python -m febio_platform.app.solver_worker`; `init: true`; `stop_grace_period: 30s`; `cpus: ${SOLVER_CPUS}`; `mem_limit: ${SOLVER_MEMORY_LIMIT}`; healthcheck `["CMD-SHELL", "celery -A febio_platform.app.worker inspect worker_facts -d solver@$$HOSTNAME --timeout 5"]` (shell form, so `$$HOSTNAME` expands; interval 120 s, start interval 10 s, start period 90 s) |
| `deploy/compose.prod.yaml` | `solver-worker`: GHCR image, prod environment, logging, `cpus` default 1.5, `mem_limit` default 3g (REQ-SR-071) |
| `.github/ci/compose.cache*.yaml` | `solver-worker` reads and writes the backend layer cache |

`deploy.sh` is unchanged: `docker compose up --detach --wait` fails if `solver-worker` does not
become healthy (REQ-SR-064).

## Configuration

| Variable | Read by | Default | Meaning |
| --- | --- | --- | --- |
| `SOLVER_THREADS` | `Settings.solver_threads` | `2` | OpenMP threads per run (REQ-SR-018) |
| `SOLVER_STALL_TIMEOUT_SECONDS` | `Settings.solver_stall_timeout_seconds` | `600` | default stall timeout (REQ-SR-034) |
| `SOLVER_CPUS` | Compose | `0` (no limit) locally, `1.5` on staging | CPU limit of `solver-worker` (REQ-SR-023); commented out in `.env.example`, because the staging VM's `.env` starts from it |
| `SOLVER_MEMORY_LIMIT` | Compose | `4g` locally, `3g` on staging | memory limit of `solver-worker` (REQ-SR-023); commented out like `SOLVER_CPUS` |
| `SOLVER_EXECUTABLE` | `Settings.solver_executable` | `febio4` | the solver binary on `PATH`; operators leave it, tests point it at a fake solver |

All `SOLVER_*` variables go into `.env.example` and spec 001
`contracts/configuration-and-logs.md` (REQ-SR-070; `test_req_bf_064_example_lists_every_setting`).
The pinned FEBio version is not a variable: the image writes it to `/opt/febio/VERSION`, and
the startup check reads that file (research R1).

## Log events (ADR-004)

| Event | Level | Fields |
| --- | --- | --- |
| `solver_check_ok` | info | `solver_version`, `seconds` |
| `solver_check_failed` | error | `reason` (with the exit code and the last stderr line when the smoke model did not end normally, stalled, timed out or was killed), `error_output` (last ≤ 20 stderr lines of ≤ 500 characters, or null; REQ-SR-078) |
| `solver_leftover_killed` | warning | `pids` |
| `solver_start_without_child_setup` | warning | `threads` |
| `solver_run_started` | info | `job_id` (context), `run_id`, `solver_version`, `threads`, `stall_timeout_seconds`, `max_runtime_seconds` |
| `solver_run_finished` | info | once per run, however it ended: `run_id`, `outcome` (`succeeded`, `failed`, `stalled`, `killed`, `timed_out`, `aborted`, `cancelled`), `stop_reason`, `exit_code`, `run_seconds`, `sim_time`, `output_bytes`, `error_output` (last ≤ 20 stderr lines of ≤ 500 characters when the run did not succeed, else null; REQ-SR-078) |

No event contains model or result file contents (REQ-SR-072).

## CI smoke command

```bash
docker compose exec api python -m febio_platform.app.solver_smoke [--time-steps N] [--max-runtime S] [--no-wait]
```

Prints the job result as JSON; exit code 0 only if the job succeeded with normal termination
and the reaction force is within 0.5 % of 0.02481 N (REQ-SR-060 to REQ-SR-062). `--no-wait`
only submits and prints the queued job (the e2e stopping tests use it). Needs
`DUMMY_JOBS_ENABLED=true` (local, CI); the job type does not exist on staging.
