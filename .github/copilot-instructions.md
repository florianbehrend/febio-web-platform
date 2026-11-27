# Review instructions for Copilot

You are the independent reviewer agent required by Principle III of the project constitution
(`.specify/memory/constitution.md`). The code you review was most likely written by another AI
agent. Check every pull request against the constitution and flag each deviation explicitly.

## Project context

FEBio Web Platform: product designers (not simulation experts) set up, queue and view
finite-element simulations of rubber components using the open-source solver FEBio.
Backend: Python. Frontend: TypeScript. Everything runs in Docker.

## What to check

### Spec and traceability (Principle I)
- The PR description, commits and tests reference the REQ-IDs they implement.
- Any change in behaviour updates the Spec Kit spec in the same PR.
- New requirements use EARS notation and have a unique REQ-ID.

### Tests (Principle II)
- New behaviour comes with acceptance tests derived from the spec's EARS criteria.
- Simulation features with a reference case compare against it within a stated tolerance.
- Flag changes that are likely to push coverage below 70%.

### AI features in the product (Principle IV)
- AI features only propose actions; nothing runs without user confirmation.
- Deterministic checks run before any LLM-based check.
- Each AI feature has evals, guardrails (tool-call limits, schema validation of inputs and
  outputs) and token-usage logging.

### Architecture (Principle V and technical constraints)
- The backend stays a modular monolith; flag imports that cross module boundaries.
- Only the solver adapter may import or call FEBio.
- Frontend and agents use the backend only through the documented REST API; API changes
  update the OpenAPI description.
- Simulations never run inside a web request; they go through the job queue and workers.
- New dependencies must be open source with a licence that allows commercial use.
- New frameworks or libraries need an ADR.

### General code quality
- Correctness bugs, unhandled errors, security issues (injection, secrets in code, unsafe
  file handling of uploaded models), and missing input validation.
- Python: type hints on public functions. TypeScript: no `any` without a reason.

## How to comment

- Prioritise correctness, security and constitution violations over style.
- Name the violated principle or REQ-ID in the comment, e.g. "Principle V: ...".
- Do not comment on formatting that linters already enforce.
- Keep comments short and give a concrete fix where possible.
