# Quickstart & Validation Guide: Backend Foundation

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

This guide proves the feature works end to end. Each scenario names the requirements and
success criteria it validates. Endpoint shapes are in
[contracts/openapi.yaml](contracts/openapi.yaml); configuration and log fields are in
[contracts/configuration-and-logs.md](contracts/configuration-and-logs.md).

## Prerequisites

- Docker Engine with Docker Compose v2 (`docker compose version`)
- git
- `curl` and `jq` (only for the manual checks below)

For running tests outside Docker: [uv](https://docs.astral.sh/uv/) (installs Python 3.13
itself).

## 1. Start the stack (US1, REQ-BF-060, REQ-BF-061, SC-001)

```bash
git clone <repo-url> && cd febio-web-platform
cp .env.example .env
docker compose up --build
```

`.env.example` turns on the dummy job endpoint (`DUMMY_JOBS_ENABLED=true`), which is off by
default (REQ-BF-045).

Expected: `db` and `broker` become healthy, `migrate` runs and exits with code 0, then `api`,
`worker` and `scheduler` start. No other manual step is needed.

## 2. Health (US1, REQ-BF-010 to REQ-BF-015)

```bash
curl -s -i http://localhost:8000/api/v1/health
```

Expected: `HTTP/1.1 200`, body with `"status": "ok"` and `backend`, `database`, `queue`,
`worker` all `"ok"`.

Database down:

```bash
docker compose stop db
curl -s -o /dev/null -w '%{http_code} %{time_total}\n' http://localhost:8000/api/v1/health
docker compose start db
```

Expected: `503` in under 2 s; body shows `database` as `unavailable`.

Worker down (informational only):

```bash
docker compose stop worker
curl -s http://localhost:8000/api/v1/health | jq '.status, .components.worker.status'
docker compose start worker
```

Expected: `"ok"` and `"unavailable"`.

## 3. Dummy job lifecycle (US2, REQ-BF-030 to REQ-BF-039, SC-003)

```bash
JOB=$(curl -s -X POST http://localhost:8000/api/v1/jobs/dummy \
  -H 'Content-Type: application/json' -d '{"duration_seconds": 5}' | jq -r .job_id)
for i in $(seq 1 8); do curl -s http://localhost:8000/api/v1/jobs/$JOB | jq -r .status; sleep 1; done
curl -s http://localhost:8000/api/v1/jobs/$JOB | jq
```

Expected: the POST returns `202` with `status: queued` in under 1 s; polling shows `running`,
then `succeeded` within 10 s; the final body has the fixed `result`.

Failure path:

```bash
curl -s -X POST http://localhost:8000/api/v1/jobs/dummy -d '{"should_fail": true}' \
  -H 'Content-Type: application/json' | jq -r .job_id
```

Expected: the job ends `failed` with `error.code = job_error` and
`error.message = "dummy job failed on request"`.

Validation and not-found errors (REQ-BF-004, REQ-BF-005, REQ-BF-036):

```bash
curl -s -X POST http://localhost:8000/api/v1/jobs/dummy -H 'Content-Type: application/json' \
  -d '{"duration_seconds": -1}' | jq
curl -s http://localhost:8000/api/v1/jobs/00000000-0000-4000-8000-000000000000 | jq
```

Expected: `422` Problem Details with `errors[0].field = "body.duration_seconds"`; `404` Problem
Details.

Queue down (REQ-BF-037):

```bash
docker compose stop broker
curl -s -i -X POST http://localhost:8000/api/v1/jobs/dummy
docker compose start broker
```

Expected: `503` Problem Details; no new job row exists
(`docker compose exec db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "select count(*) from job where status='queued'"`
is unchanged).

## 4. Worker loss (REQ-BF-044, clarification Q1)

```bash
JOB=$(curl -s -X POST http://localhost:8000/api/v1/jobs/dummy -H 'Content-Type: application/json' \
  -d '{"duration_seconds": 60}' | jq -r .job_id)
sleep 3 && docker compose kill worker && docker compose start worker
sleep 40 && curl -s http://localhost:8000/api/v1/jobs/$JOB | jq '.status, .error'
```

Expected: `"failed"` with `error.code = "worker_lost"`; the job did not run again.

## 5. Persistence across restarts (REQ-BF-024, SC-005)

```bash
docker compose down && docker compose up -d
curl -s http://localhost:8000/api/v1/jobs/$JOB | jq .status
```

Expected: the job from step 4 is still returned with its last status.

## 6. Load (SC-004)

```bash
for i in $(seq 1 20); do curl -s -o /dev/null -X POST http://localhost:8000/api/v1/jobs/dummy \
  -H 'Content-Type: application/json' -d '{"duration_seconds": 2}' & done; wait
curl -s -o /dev/null -w '%{time_total}\n' http://localhost:8000/api/v1/health
```

Expected: health answers in under 1 s; all 20 jobs reach `succeeded`.

## 7. API docs and contract (US3, REQ-BF-001 to REQ-BF-003, SC-002)

- Open <http://localhost:8000/api/docs>: health, dummy job submission and job status are listed
  with inputs, outputs and errors.
- `curl -s http://localhost:8000/api/v1/openapi.json | jq .openapi` → `"3.1.0"`.
- Drift check (same as CI):

  ```bash
  cd backend && uv run python -m febio_platform.app.export_openapi > openapi.json && git diff --exit-code openapi.json
  ```

Dummy endpoint disabled (REQ-BF-046):

```bash
DUMMY_JOBS_ENABLED=false docker compose up -d api
curl -s -o /dev/null -w '%{http_code}\n' -X POST http://localhost:8000/api/v1/jobs/dummy   # 404
curl -s http://localhost:8000/api/v1/openapi.json | jq '.paths | has("/api/v1/jobs/dummy")'  # false
```

## 8. Logs (US5, REQ-BF-070 to REQ-BF-073, SC-007)

Step 5 recreated the containers, so submit a fresh job and read its logs:

```bash
JOB=$(curl -s -X POST http://localhost:8000/api/v1/jobs/dummy -H 'Content-Type: application/json' \
  -d '{"duration_seconds": 1}' | jq -r .job_id)
sleep 5
docker compose logs --no-log-prefix api worker | grep "$JOB" | jq -c '{service, event, from_status, to_status}'
```

Expected: valid JSON lines from both `api` and `worker` covering every status change of the
job; no line contains the database password.

## 9. Configuration (US6, REQ-BF-062, REQ-BF-063)

```bash
docker compose run --rm -e DATABASE_URL= api
docker compose run --rm -e DATABASE_URL=not-a-url api
```

Expected: each exits immediately with a non-zero code and a `Configuration error:` line naming
`DATABASE_URL`, without a traceback and without printing the value.

## 10. Quality gates (REQ-BF-052, REQ-BF-053, REQ-BF-065, REQ-BF-080, SC-006, SC-008)

```bash
cd backend
uv sync
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run lint-imports
uv run pytest --cov --cov-fail-under=70     # unit, contract, architecture
docker compose up -d db broker && uv run pytest -m integration
docker run --rm -v "$PWD/..:/repo" ghcr.io/gitleaks/gitleaks:v8.21.2 git /repo --config /repo/.gitleaks.toml --redact --no-banner   # same as CI
```

Expected: all commands succeed; the architecture tests confirm seeded boundary violations are
caught.

## Stop and reset (REQ-BF-066)

```bash
docker compose down        # stop, keep data
docker compose down -v     # stop and delete all data
```
