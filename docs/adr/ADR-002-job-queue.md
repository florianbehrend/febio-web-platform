---
status: accepted
date: 2026-11-30
decision-makers: FEBio Web Platform team (5 members)
consulted: Claude Code (drafting agent), project partner contact (suggested Kestra)
informed: Course supervisors
---

# ADR-002: Use Celery with Redis as the job queue for FEBio simulations

## Context and Problem Statement

The constitution (v1.1.0, Technical Constraints) states that simulations MUST NOT run inside a
web request and MUST always go through a job queue and be executed by workers. A single FEBio
run of an O-ring model can take from seconds to many minutes and is CPU-bound. The backend is
FastAPI ([ADR-001](ADR-001-backend-framework.md)), and everything runs in Docker.

Today a user submits one simulation at a time. Later, the project partner wants design studies:
parameter sweeps that start tens to hundreds of FEBio runs at once and then combine the
results. The project partner named Kestra as a tool they know for this kind of orchestration.

Which job queue should run FEBio simulations outside HTTP requests: Celery, RQ, Dramatiq or
Kestra?

## Decision Drivers

1. **Fit with FastAPI and Python.** Jobs are Python functions that call the solver adapter
   (Principle V). Submitting a job from an endpoint must be simple and must not block it.
2. **Job status tracking.** Users need to see queued, running, finished and failed jobs, and
   ideally progress, through the REST API.
3. **Retries and failure handling.** Worker crashes, timeouts and solver failures must be
   handled predictably, without running the same simulation twice by accident.
4. **Scaling to many parallel simulations later** (design studies): more workers, fan-out of
   many runs and a step that collects their results.
5. **Operational complexity for a student team:** number of extra services, configuration,
   local development in Docker Compose.
6. **Documentation and how well AI agents know it,** since agents write most of the code.
7. **Licence** must allow commercial use (Technical Constraints).

## Considered Options

- **Celery** with Redis as broker and result backend
- **RQ** (Redis Queue)
- **Dramatiq** with Redis
- **Kestra** (named by the project partner)

## Decision Outcome

Chosen option: **Celery with Redis**, because it is the most widely used Python task queue,
has built-in task states, retries, time limits and primitives for fan-out and fan-in
(`group`, `chord`) that fit later design studies, and AI agents know it best. Redis is one
small extra container, and it can also serve as a cache and pub/sub channel for live job
status.

Kestra is **not** chosen as the job queue, but it is **not ruled out**. It is a workflow
orchestrator, not a task queue, and it fits a different layer: coordinating large parameter
studies. It can be added later on top of the Celery-based job API (see
[More Information](#more-information)).

### Consequences

- Good, because a FastAPI endpoint submits a job with one non-blocking call
  (`send_task` / `.delay()`) and returns a job ID at once.
- Good, because Celery tracks task states (`PENDING`, `STARTED`, `RETRY`, `SUCCESS`,
  `FAILURE`) and supports custom states, so workers can report progress such as the solver's
  current time step.
- Good, because retries (`autoretry_for`, backoff), soft and hard time limits and late
  acknowledgement (`acks_late`) are built in.
- Good, because scaling means starting more worker containers. `group` and `chord` already
  cover "run N simulations, then aggregate", which is the core of a design study.
- Good, because Flower (BSD licence) gives a ready-made monitoring UI for queues and workers.
- Bad, because Celery has many settings and some defaults that are wrong for long, CPU-heavy
  jobs. We MUST set them explicitly (see Confirmation) and document them in AGENTS.md.
- Bad, because Celery's result backend is not a durable job history: results in Redis expire.
  The platform's own database MUST be the source of truth for job records, and Celery state
  is only used to update it.
- Bad, because Celery tasks are synchronous functions. This is fine for FEBio (a subprocess),
  but agents must not write `async def` tasks or share the FastAPI event loop with workers.
- Neutral, because Redis licensing changed: Redis 7.4+ is no longer BSD-licensed (Redis 8 is
  available under AGPLv3, SSPL or RSAL). **Resolved (2026-11-30, spec 001 research R4): the
  broker is Valkey 8** (BSD-3-Clause), a drop-in Redis fork that Celery uses through the same
  `redis://` protocol. "Redis" in this ADR means the Redis protocol; the image is Valkey.
- Neutral, because the Celery result backend is not used (`task_ignore_result = True`); job
  status lives only in the platform database (spec 001 research R5).

### Confirmation

This decision is followed when:

- Simulations are only started by Celery tasks in worker containers. No endpoint and no
  module other than the jobs/worker module calls the solver adapter's run function
  directly; import-linter contracts in CI enforce this.
- Docker Compose has separate `api`, `worker` and `redis` (or `valkey`) services.
- Worker configuration for long CPU-bound runs is set explicitly and reviewed:
  `worker_prefetch_multiplier = 1`, `task_acks_late = True`,
  `task_reject_on_worker_lost = True`, a `task_time_limit` per job type, and a Redis
  `visibility_timeout` longer than the longest allowed simulation (otherwise Redis redelivers
  long-running jobs and they run twice). Since 2026-12-01 the timeout is derived from
  `JOB_MAX_RUNTIME_LIMIT_SECONDS`, and job types with longer runtimes are rejected
  (spec 001, REQ-BF-047).
- A redelivered message is **not a retry**. When a worker receives a job that is already
  `running`, it marks the job `failed` with reason `worker_lost` instead of running it again
  (spec 001, REQ-BF-044; research R7).
- Worker concurrency matches FEBio's threading (for example one task per worker container,
  with `OMP_NUM_THREADS` set to the container's CPU count), so parallel runs do not compete
  for the same cores.
- Job status in the REST API is read from the platform database, which workers update.
- Tasks are idempotent: a retried task for the same job ID does not create duplicate results.

## Pros and Cons of the Options

### Celery with Redis

Distributed task queue for Python. Licence: BSD-3-Clause. Broker/backend: Redis or Valkey
(see licence note above), also RabbitMQ and others.

- Good, because it is plain Python and independent of the web framework; FastAPI + Celery is
  a very common, well-documented combination. (Driver 1)
- Good, because task states, custom progress states and a result backend are built in.
  (Driver 2)
- Good, because retries with backoff, time limits, `acks_late` and dead-letter handling via
  the broker are built in. (Driver 3)
- Good, because workers scale horizontally, queues can be routed (for example a separate
  queue for large studies), and `group`/`chord` support fan-out and fan-in. (Driver 4)
- Good, because it has the largest community, mature documentation, Flower for monitoring,
  and AI agents produce correct Celery code reliably. (Driver 6)
- Bad, because configuration is large and some defaults (prefetching, early
  acknowledgement, Redis visibility timeout) are unsafe for long jobs. (Driver 5)
- Bad, because `chord` on Redis and some advanced features have known edge cases; we should
  keep usage simple until design studies are specified. (Driver 4)

### RQ (Redis Queue)

Simple Redis-backed job queue. Licence: BSD-2-Clause.

- Good, because it is the simplest option: few concepts, little configuration, easy to read.
  (Driver 5)
- Good, because job status (`queued`, `started`, `finished`, `failed`) and job metadata are
  built in and easy to read through the API. (Driver 2)
- Good, because retries (`Retry`) and job timeouts are supported. (Driver 3)
- Neutral, because it scales by adding workers, and job dependencies (`depends_on`) allow
  simple chains, but there is no built-in fan-in primitive like `chord`. (Driver 4)
- Bad, because it only supports Redis, and scheduling and richer workflows need add-ons.
  (Drivers 4, 5)
- Bad, because its community, ecosystem and agent familiarity are smaller than Celery's.
  (Driver 6)

### Dramatiq with Redis

Task queue designed as a simpler, more reliable alternative to Celery. Licence: LGPL-3.0.

- Good, because it has safe defaults: acknowledgement after processing, automatic retries
  with exponential backoff and time limits are on by default. (Driver 3)
- Good, because its API is small and its configuration is simpler than Celery's.
  (Driver 5)
- Good, because it supports groups and pipelines, and scales by adding workers.
  (Driver 4)
- Bad, because job status and results need extra middleware (`Results`) or our own
  tracking; there is no built-in state model as rich as Celery's. (Driver 2)
- Bad, because it has a smaller community and fewer examples with FastAPI, so agents produce
  less reliable code for it. (Driver 6)
- Neutral, because the LGPL-3.0 licence allows commercial use when used as an unmodified
  library, but it is a copyleft licence the team would need to confirm. (Driver 7)

### Kestra

Event-driven workflow orchestration platform (Java). Workflows are written in YAML and can run
Python scripts or containers as tasks. Licence: Apache-2.0 (open-source edition).

- Good, because the project partner already knows it, which may ease handover and integration with
  their other workflows.
- Good, because it is strong at large, multi-step workflows: parameter sweeps, parallel
  branches, scheduling, a web UI with run history, logs and retries per step. (Drivers 3, 4)
- Bad, because it is a separate platform, not a Python library. It needs its own server
  (JVM), its own database (for example PostgreSQL) and its own deployment, which is a lot of
  extra operations for a student team. (Driver 5)
- Bad, because simulations would be defined as YAML flows outside the Python codebase. The
  FastAPI backend would talk to Kestra over its HTTP API instead of calling tasks directly,
  which splits job logic between two systems and makes job status a remote lookup.
  (Drivers 1, 2)
- Bad, because the solver adapter would have to run inside Kestra's task containers, which
  makes the Principle V boundary harder to enforce and test with our CI.
- Bad, because AI agents know it far less well than Python task queues, and there are fewer
  examples of it embedded in a web application. (Driver 6)
- Neutral, because it is built for orchestration of workflows that span systems, which is
  more than one web application needs today, but may match design studies later.

### Summary

| Driver                    | Celery + Redis          | RQ                   | Dramatiq             | Kestra                         |
| ------------------------- | ----------------------- | -------------------- | -------------------- | ------------------------------ |
| 1. Fit with FastAPI/Python | Very good              | Very good            | Very good            | Separate platform, HTTP API    |
| 2. Status tracking        | Built in, custom states | Built in, simple     | Needs middleware     | Built in (in Kestra UI/API)    |
| 3. Retries                | Built in, needs tuning  | Basic                | Built in, safe defaults | Built in per step           |
| 4. Scaling, design studies | Workers + group/chord  | Workers, simple chains | Workers + groups   | Strongest for large workflows  |
| 5. Operational complexity | Medium (1 extra service) | Low (1 extra service) | Low–medium (1 extra service) | High (server + DB + JVM) |
| 6. Docs / agent knowledge | Best                    | Good                 | Fair                 | Limited                        |
| 7. Licence                | BSD-3 (+ Redis/Valkey note) | BSD-2            | LGPL-3.0             | Apache-2.0                     |

## More Information

- Builds on [ADR-001: FastAPI as the backend framework](ADR-001-backend-framework.md).
- Constitution: [`.specify/memory/constitution.md`](../../.specify/memory/constitution.md),
  Principle V and the Technical Constraints section.
- Celery: <https://docs.celeryq.dev>
- RQ: <https://python-rq.org>
- Dramatiq: <https://dramatiq.io>
- Kestra: <https://kestra.io>
- Valkey: <https://valkey.io>
- **Adding Kestra later.** When design studies are specified, Kestra can be added as an
  orchestration layer on top of this decision rather than replacing it. A Kestra flow would
  generate the parameter combinations, submit each run through the platform's documented
  REST API (Principle V), poll job status and run the aggregation step. Celery workers keep
  executing single FEBio runs, and the solver adapter stays the only place that touches
  FEBio. That decision, if taken, gets its own ADR.
- **Revisit this decision** if Celery's configuration or reliability on Redis causes repeated
  problems (consider Dramatiq or RabbitMQ as broker), or if design studies need workflow
  features beyond `group`/`chord` (consider Kestra as described above). Record any change as
  a new ADR that supersedes this one.
