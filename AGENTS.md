# AGENTS.md

Guidance for AI agents working in this repository. The project constitution
(`.specify/memory/constitution.md`) takes precedence over this file.

## Pull request review

Every pull request is reviewed by a reviewer agent that did not write the code
(constitution Principle III). When you review a pull request, check it against the
rules below and name the violated rule in each finding, e.g. "Principle V: ...".

### Spec and traceability (Principle I)

- The PR description, commits and tests reference the REQ-IDs they implement.
- Any change in behaviour updates the Spec Kit spec in the same PR.
- New requirements use EARS notation and have a unique REQ-ID.

### Tests (Principle II)

- New behaviour comes with acceptance tests derived from the spec's EARS criteria.
- Simulation features with a reference case (analytical solution, published result or
  reference provided by the project partner) compare against it within a stated tolerance.
- Flag changes that are likely to push code coverage below 70%.

### AI features in the product (Principle IV)

- AI features only propose actions; nothing is executed without user confirmation.
- Deterministic checks run before any LLM-based check.
- Each AI feature has evals, guardrails (tool-call limits, schema validation of inputs
  and outputs) and token-usage logging.

### Architecture (Principle V and technical constraints)

- The backend stays a modular monolith; flag imports that cross module boundaries.
- Only the solver adapter may import or call FEBio.
- Frontend and agents use the backend only through the documented REST API; API
  changes update the OpenAPI description.
- Simulations never run inside a web request; they go through the job queue and workers.
- Backend code is Python, frontend code is TypeScript, and everything runs in Docker.
- New dependencies are open source with a licence that allows commercial use.
- New frameworks or libraries come with an ADR.

### General code quality

- Correctness bugs, unhandled errors and missing input validation.
- Security issues: injection, secrets in code, unsafe handling of uploaded model files.
- Python: type hints on public functions. TypeScript: no `any` without a reason.

### How to report

- Prioritise correctness, security and constitution violations over style.
- Do not comment on formatting that linters already enforce.
- Keep each finding short and give a concrete fix where possible.

### When the review runs

Claude Code Review runs once when a pull request is opened, reopened or marked ready for
review, not on every push. To get another review after new commits, add the label
`claude-review` to the pull request; it is removed automatically after the review.
