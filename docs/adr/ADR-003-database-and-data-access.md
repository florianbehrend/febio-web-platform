---
status: accepted
date: 2026-11-30
decision-makers: FEBio Web Platform team (5 members)
consulted: Claude Code (drafting agent)
informed: Course supervisors
---

# ADR-003: Use PostgreSQL with SQLAlchemy 2.0, Alembic and psycopg 3

## Context and Problem Statement

The backend must store data in a relational database, keep every schema change as a versioned
migration and apply migrations automatically (spec 001, REQ-BF-020 to REQ-BF-024). The API and
the Celery workers ([ADR-002](ADR-002-job-queue.md)) both write job records concurrently, and
status changes must be atomic so a job cannot run twice. Which database, data access library
and migration tool should we use?

## Decision Drivers

1. Safe concurrent writes from several containers (API, workers, scheduler).
2. JSON storage for job parameters and results, whose shape differs per job type.
3. Typed models that work with mypy and FastAPI/Pydantic ([ADR-001](ADR-001-backend-framework.md)).
4. Migrations generated from models, reviewed as code, applied automatically.
5. Works from both synchronous Celery tasks and the FastAPI app.
6. Familiar to the team and to AI agents; licences allow commercial use.

## Considered Options

- PostgreSQL + SQLAlchemy 2.0 + Alembic + psycopg 3
- PostgreSQL + SQLModel + Alembic
- SQLite + SQLAlchemy 2.0 + Alembic

## Decision Outcome

Chosen option: **PostgreSQL 17 + SQLAlchemy 2.0 (typed ORM) + Alembic + psycopg 3**, because it
is the standard, best-documented combination for FastAPI, PostgreSQL handles concurrent
writers and `jsonb` well, and psycopg 3 serves both sync and async code with one driver.

Database access is **synchronous** in both API and worker (spec 001 research R3). Endpoints
that use the database are plain `def` functions.

### Consequences

- Good, because conditional `UPDATE ... WHERE status = ...` statements give atomic,
  forward-only job transitions without extra locking.
- Good, because `jsonb` stores per-job-type parameters and results without schema changes.
- Good, because Alembic autogenerate produces migrations that reviewers see in pull requests.
- Bad, because PostgreSQL is one more container to run locally (handled by Docker Compose).
- Neutral, because psycopg 3 is LGPL-3.0. It is used as an unmodified library, which allows
  commercial use; the team accepts this.

### Confirmation

- `backend/migrations/` holds Alembic revisions; CI fails if `alembic check` finds model
  changes without a migration.
- Integration tests run against a real PostgreSQL 17 container.

## Pros and Cons of the Options

### PostgreSQL + SQLAlchemy 2.0 + Alembic + psycopg 3

- Good, because it is the most common FastAPI persistence stack; agents know it well.
- Good, because SQLAlchemy 2.0's `Mapped[...]` models are fully typed.
- Bad, because SQLAlchemy has a large API surface; we restrict ourselves to the 2.0 style.

### PostgreSQL + SQLModel + Alembic

- Good, because one class can serve as ORM model and API schema.
- Bad, because it mixes persistence and API shape, which works against module boundaries.
- Bad, because it lags SQLAlchemy features and has a smaller maintainer group.

### SQLite + SQLAlchemy 2.0 + Alembic

- Good, because there is no database server.
- Bad, because one database file shared by several containers is unsafe for concurrent
  writes, and behaviour differs from any production database.

## More Information

- Spec: [specs/001-backend-foundation](../../specs/001-backend-foundation/spec.md); research R2, R3, R5.
- Licences: PostgreSQL (PostgreSQL Licence), SQLAlchemy and Alembic (MIT), psycopg 3 (LGPL-3.0).
