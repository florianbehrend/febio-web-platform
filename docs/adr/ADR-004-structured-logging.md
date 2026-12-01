---
status: accepted
date: 2026-11-30
decision-makers: FEBio Web Platform team (5 members)
consulted: Claude Code (drafting agent)
informed: Course supervisors
---

# ADR-004: Use structlog for structured JSON logging

## Context and Problem Statement

API requests and job execution must be logged as structured entries that can be followed
across the API and the worker by one identifier (spec 001, REQ-BF-070 to REQ-BF-074, SC-007).
Later, AI features must log token usage (constitution Principle IV). Logs from our code,
Uvicorn, SQLAlchemy and Celery should share one format. Which logging library should we use?

## Decision Drivers

1. One JSON object per line, with timestamp, level, module and event.
2. Context binding (request ID, job ID) that follows a request through FastAPI's thread pool
   and into Celery tasks.
3. Works with the standard `logging` module, so third-party logs use the same format.
4. Readable console output for local development.
5. Well known to the team and AI agents; licence allows commercial use.

## Considered Options

- structlog
- python-json-logger (stdlib formatter)
- loguru

## Decision Outcome

Chosen option: **structlog**, configured to render through the stdlib `logging` module: JSON
in containers and CI, readable console output when `LOG_FORMAT=console`. Request and job IDs
are bound with `structlog.contextvars`.

### Consequences

- Good, because context variables propagate through FastAPI's thread pool, so every entry in a
  request carries its request ID without passing it around.
- Good, because Celery, Uvicorn and SQLAlchemy logs are rendered in the same format.
- Good, because token-usage logging for AI features can reuse the same events and fields.
- Bad, because structlog's processor chain needs careful one-time setup; it lives in
  `febio_platform.core.logging` and agents must not configure logging elsewhere.

### Confirmation

- Tests assert that a request produces exactly one `http_request` entry and every job status
  change one `job_status_changed` entry, as valid JSON.
- A test asserts that secrets from settings never appear in log output.

## Pros and Cons of the Options

### structlog

- Good, because it has first-class context binding and stdlib integration.
- Good, because it is widely used and documented (licence: MIT or Apache-2.0).
- Bad, because its configuration model takes some learning.

### python-json-logger

- Good, because it is a simple stdlib formatter.
- Bad, because it has no context binding; request and job IDs must be added by hand.

### loguru

- Good, because it is very easy to start with.
- Bad, because it replaces the stdlib model, which makes Celery and Uvicorn integration
  awkward.

## More Information

- Spec: [specs/001-backend-foundation](../../specs/001-backend-foundation/spec.md); research R11;
  log format in [contracts/configuration-and-logs.md](../../specs/001-backend-foundation/contracts/configuration-and-logs.md).
- OpenTelemetry (traces, metrics) can be added later on top of this decision.
