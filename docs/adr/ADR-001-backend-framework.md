---
status: accepted
date: 2026-11-30
decision-makers: FEBio Web Platform team (5 members)
consulted: Claude Code (drafting agent)
informed: Course supervisors, project partner contact
---

# ADR-001: Use FastAPI as the backend web framework

## Context and Problem Statement

The FEBio Web Platform needs a Python backend that lets product designers set up, queue and
view FEBio simulations of rubber components. The constitution (v1.1.0) fixes several
constraints but leaves the concrete framework to an ADR ("Technical Constraints"):

- The backend is written in Python and runs in Docker.
- It is API-first: the TypeScript frontend and any agents talk to it only through a documented
  REST API with an OpenAPI description (Principle V).
- It is a modular monolith with clearly separated modules, and only a solver adapter may touch
  FEBio (Principle V).
- Simulations never run inside a web request; they go through a job queue and workers.
- AI features need schema validation of inputs and outputs (Principle IV).
- Only open-source dependencies with licences that allow commercial use are allowed.

The team is five students in a practical course, and AI coding agents write most of the code.
The framework therefore has to be easy to learn, easy to review, and hard for agents to misuse.

Which web framework should the backend use: FastAPI or Django with Django Ninja?

## Decision Drivers

1. **Automatic OpenAPI.** The OpenAPI description is the contract between backend, frontend and
   agents. It should be generated from code so it cannot drift.
2. **Async support.** Job status updates (polling, Server-Sent Events or WebSockets), file
   uploads of meshes and results, and calls to LLM APIs are I/O-bound.
3. **Built-in admin, auth and ORM.** Batteries reduce the amount we must build and decide.
4. **Learning curve for a 5-person student team**, including how well AI agents generate and
   reviewers can check code in the framework.
5. **Fit with the constitution:** API-first, modular monolith with enforceable module
   boundaries, Python, schema validation, commercial-use licences.

## Considered Options

- **FastAPI** (with Pydantic v2; ORM and migrations chosen separately)
- **Django + Django Ninja** (Django ORM, migrations, auth and admin; Ninja for the REST API)

Django REST Framework was not considered: its OpenAPI support depends on a third-party add-on
(drf-spectacular) and it has no first-class async views, so it scores below both options on the
first two drivers.

## Decision Outcome

Chosen option: **FastAPI**, because the OpenAPI contract and Pydantic schemas are the core of
the framework rather than an add-on, it is natively async, and its small, explicit surface fits
an API-only backend built mostly by AI agents and reviewed by students. Django's main advantages
(admin, server-rendered pages, built-in auth) matter less for a backend that serves a separate
TypeScript frontend, and the gaps can be closed with well-known libraries.

The decision is narrow: it chooses the web framework only. The following decisions follow from
it and MUST each get their own ADR during the plan phase:

- ORM and migrations (expected: SQLAlchemy 2.0 + Alembic)
- Job queue and workers (e.g. Celery, Dramatiq, RQ or arq)
- Authentication and user management (e.g. fastapi-users, or an external identity provider)
- Module boundary enforcement (e.g. import-linter contracts in CI)
- Whether an admin interface is needed at all (e.g. SQLAdmin)

### Consequences

- Good, because OpenAPI 3.1 and interactive docs (`/docs`, `/redoc`) are generated from type
  hints and Pydantic models, so the API contract stays in sync with the code. The frontend can
  generate a typed TypeScript client from it.
- Good, because Pydantic models can be shared by the API layer, the solver adapter's input and
  output schemas, and the guardrails of AI features (Principle IV).
- Good, because `APIRouter` per module and dependency injection (`Depends`) map cleanly onto a
  modular monolith: each module exposes one router and a public service interface.
- Good, because async endpoints are the default, which suits job-status streaming, large file
  transfers and LLM calls.
- Good, because the framework is small and explicit; most behaviour is visible in the endpoint
  signature, which makes agent-written code easier to review.
- Bad, because we must choose, integrate and learn an ORM, migrations, auth and (if needed) an
  admin ourselves. This adds several ADRs and some setup work in the first sprint.
- Bad, because FastAPI does not prescribe a project structure. Without an agreed layout and
  automated boundary checks, modules may become tangled. We mitigate this with a documented
  layout in AGENTS.md and import-linter contracts in CI.
- Bad, because mixing async endpoints with blocking code (sync DB drivers, file I/O, CPU work)
  can stall the event loop. Rules for when to use `async def` versus `def` MUST be stated in
  AGENTS.md.
- Neutral, because the job queue is independent of the web framework. Simulations run in
  workers either way, as the constitution requires.

### Confirmation

This decision is followed when:

- The backend's `pyproject.toml` depends on `fastapi` and not on `django`.
- CI exports the OpenAPI schema from the app and fails if the committed `openapi.json` is out of
  date (contract-drift check).
- Each backend module registers its own `APIRouter`, and import-linter contracts in CI forbid
  cross-module imports other than through public interfaces, and any import of FEBio outside the
  solver adapter.
- Human reviewers and the reviewer agents check new PRs against this ADR.

## Pros and Cons of the Options

### FastAPI

Web framework on Starlette (ASGI) and Pydantic. Licence: MIT.

- Good, because OpenAPI generation is built in and complete, including request/response models,
  validation errors and security schemes. (Driver 1)
- Good, because it is async-first on ASGI, with WebSockets and background responses supported
  natively. (Driver 2)
- Good, because the API is small: routing, Pydantic models and dependency injection cover most
  of what the team needs to learn. Documentation and tutorials are extensive, and AI agents
  generate idiomatic FastAPI code reliably. (Driver 4)
- Good, because it is built for API-only services, which is exactly what Principle V asks for.
  (Driver 5)
- Good, because Pydantic schema validation is native, which directly supports Principle IV
  guardrails. (Driver 5)
- Neutral, because routers and dependency injection support a modular layout, but the
  framework does not enforce one. (Driver 5)
- Bad, because there is no built-in ORM, migrations, auth or admin. (Driver 3)
- Bad, because the async model has pitfalls (blocking calls in `async def`) that beginners and
  agents can fall into. (Driver 4)

### Django + Django Ninja

Django (licence: BSD-3-Clause) with Django Ninja (licence: MIT), a FastAPI-style API layer that
uses Pydantic and generates OpenAPI.

- Good, because Django ships a mature ORM, migrations, authentication, permissions and an admin
  site. The admin would give the team a free UI to inspect jobs and users. (Driver 3)
- Good, because Django Ninja generates OpenAPI from Pydantic schemas, much like FastAPI.
  (Driver 1)
- Good, because Django "apps" give a conventional unit for modules, and Django's conventions
  ("one right way") reduce design decisions for a student team. (Drivers 4, 5)
- Good, because Django is very well documented and very stable, with a long-term-support
  release cycle.
- Neutral, because Ninja supports async views, but large parts of Django remain synchronous
  underneath: the async ORM interface mostly runs sync code in a thread, and transactions are
  not async. Mixing the two models needs care. (Driver 2)
- Bad, because the team must learn two layers: Django (settings, apps, ORM, middleware,
  migrations) and Ninja on top. Most Django learning material targets server-rendered pages or
  Django REST Framework, not Ninja, so examples and agent output are more likely to drift into
  patterns we do not use. (Driver 4)
- Bad, because much of Django (templates, forms, sessions-based views) is unused in an API-only
  backend with a separate TypeScript frontend, yet still shapes the project. (Driver 5)
- Bad, because Django apps commonly reference each other's models through foreign keys and
  signals, which couples modules in ways that are hard to undo in a modular monolith.
  (Driver 5)
- Bad, because Django Ninja is a smaller project maintained by a small group, so the API layer
  depends on a narrower community than FastAPI. (Driver 5)

### Summary

| Driver                         | FastAPI                        | Django + Ninja                    |
| ------------------------------ | ------------------------------ | --------------------------------- |
| 1. Automatic OpenAPI           | Built in, core feature         | Via Ninja, good                   |
| 2. Async support               | Native, end to end             | Partial; sync ORM underneath      |
| 3. Admin / auth / ORM          | None; add libraries            | All built in                      |
| 4. Learning curve (team + AI)  | Small surface, one layer       | Two layers, larger surface        |
| 5. Constitution fit            | API-only by design; needs boundary rules | Good conventions; extra unused parts, app coupling |

## More Information

- Constitution: [`.specify/memory/constitution.md`](../../.specify/memory/constitution.md),
  Principles IV and V and the Technical Constraints section.
- FastAPI: <https://fastapi.tiangolo.com>
- Django Ninja: <https://django-ninja.dev>
- MADR template: <https://adr.github.io/madr/>
- **Revisit this decision** if the team finds in the first sprints that the effort of
  assembling ORM, auth and admin outweighs the benefits, or if a requirement appears for
  server-rendered pages or a rich internal admin. Changing framework early is cheap while the
  backend is small; record any change as a new ADR that supersedes this one.
