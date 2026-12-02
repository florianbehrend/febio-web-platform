# FEBio Web Platform

A web platform that lets product designers set up, queue and view finite-element simulations
of rubber components (such as O-ring seals) with the open-source solver FEBio, without being
simulation experts.

This repository currently contains the **backend foundation** (spec
[001-backend-foundation](specs/001-backend-foundation/spec.md)): a documented HTTP API, a
health endpoint, a PostgreSQL database with migrations, and a job queue with workers. There is
no simulation logic and no frontend yet.

## Prerequisites

- Docker Engine with Docker Compose v2 (`docker compose version`)
- git
- For running tests and checks outside Docker: [uv](https://docs.astral.sh/uv/) (it installs
  Python 3.13 itself)

## Run the backend

```bash
cp .env.example .env          # local-only placeholder values
docker compose up --build     # db, broker, migrate, api, worker, scheduler, frontend
```

| What                    | Where                                    |
| ----------------------- | ---------------------------------------- |
| Frontend                | <http://localhost:4200>                  |
| API through the frontend (same origin, ADR-009) | <http://localhost:4200/api/v1/health> |
| API docs                | <http://localhost:8000/api/docs>         |
| OpenAPI description     | <http://localhost:8000/api/v1/openapi.json> |
| Health                  | <http://localhost:8000/api/v1/health>    |

Stop the stack with `docker compose down` (keeps data). Reset all data with
`docker compose down -v`.

Try a dummy job:

```bash
curl -s -X POST http://localhost:8000/api/v1/jobs/dummy \
  -H 'Content-Type: application/json' -d '{"duration_seconds": 3}'
curl -s http://localhost:8000/api/v1/jobs/<job_id>
```

## Run the checks

```bash
cd backend
uv sync
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run lint-imports
uv run pytest --cov                          # unit, contract and architecture tests
docker compose up -d db broker               # then, with DATABASE_URL/BROKER_URL pointing to them:
uv run pytest -m integration
```

The full validation guide is [quickstart.md](specs/001-backend-foundation/quickstart.md).

## How we work

- [Constitution](.specify/memory/constitution.md): principles every change must follow.
- [AGENTS.md](AGENTS.md): rules for coding agents (and a good summary for humans).
- [Architecture Decision Records](docs/adr/): why we chose FastAPI, Celery, PostgreSQL and the
  rest.
- Specs, plans and tasks live in [specs/](specs/). Every feature starts as a spec.
