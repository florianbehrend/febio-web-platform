# FEBio Web Platform Constitution

This platform lets product designers at the project partner, who are not simulation experts, set up,
queue and view finite-element simulations of rubber components such as O-ring seals, using the
open-source solver FEBio. It is built by a team of five students in a TUM practical course, with
AI coding agents doing most of the implementation.

## Core Principles

### I. Spec-Anchored Development

- Every feature MUST start as a Spec Kit spec before any implementation work begins.
- Requirements MUST be written in EARS notation (Easy Approach to Requirements Syntax), and each
  requirement MUST have a unique REQ-ID.
- Specs are living documents. Any change in behaviour MUST update the spec first, in the same
  pull request as the code change.
- Commits, tests and pull requests MUST reference the REQ-IDs they implement.

**Rationale**: When AI agents write most of the code, the spec is the main way humans control
what gets built. Tracing by REQ-ID keeps requirements, code and tests aligned and reviewable.

### II. Test-First

- Acceptance tests MUST be derived from the spec's EARS criteria and written before the
  implementation they cover.
- Code coverage MUST stay at or above 70%. CI enforces this threshold.
- When a reference case exists for a simulation feature (an analytical solution, a published
  result or a reference provided by the project partner), a test MUST compare the platform's result
  against it within a tolerance stated in the spec or test.

**Rationale**: Designers will trust simulation results they cannot check themselves. Tests based
on the spec and on reference cases are the evidence that results are correct.

### III. Human-Governed AI Development

- Claude Code is the primary coding agent. Team members MAY use other agents, provided those
  agents follow the shared specs, templates and AGENTS.md.
- Humans MUST review and approve every spec and every plan before implementation starts.
  Agents implement; humans decide.
- Every pull request MUST additionally be reviewed by a separate reviewer agent that did not
  write the code before it is merged. The reviewer agent is Claude Code Review, run
  automatically by the GitHub Action in `.github/workflows/claude-code-review.yml` when a
  pull request is opened or marked ready for review. GitHub Copilot code review runs as an
  additional reviewer. Both check pull requests against this constitution.
- Pull requests MUST come from branches in this repository, not from forks, because the
  reviewer agent cannot run on fork pull requests.

**Rationale**: Agents produce code quickly but need human direction and independent checks.
Approval gates on specs and plans, plus independent review, catch errors early, when they are
cheapest to fix.

### IV. Controlled AI in the Product

- AI features inside the application MUST only propose actions. The user MUST confirm a
  proposed action before anything is executed.
- Deterministic checks MUST always run before any LLM-based check.
- Every AI feature MUST have:
  - evals that measure its behaviour,
  - guardrails, such as limits on tool calls and schema validation of inputs and outputs,
  - token-usage logging.

**Rationale**: The users are not simulation experts and cannot always tell a wrong suggestion
from a right one. Keeping a human confirmation step, running cheap deterministic checks first and
measuring AI behaviour keep AI features safe, predictable and affordable.

### V. Modular and Swappable Architecture

- The backend MUST be a modular monolith with clearly separated modules.
- FEBio MUST only be accessed through a solver adapter. No other module may depend on FEBio
  directly.
- The backend is API-first. The frontend and any agents MUST talk to it only through a
  documented REST API with an OpenAPI description.

**Rationale**: Clear module boundaries let five people and several agents work in parallel
without conflicts. The solver adapter keeps the option to change solver version or solver. A
documented API lets frontend and agents be developed and tested independently of the backend.

## Technical Constraints

- The backend MUST be written in Python; the frontend MUST be written in TypeScript.
- Everything MUST run in Docker.
- Simulations MUST NOT run inside a web request. They MUST always go through a job queue and be
  executed by workers.
- Only open-source dependencies whose licences allow commercial use MAY be added.
- Concrete frameworks and libraries are decided in the plan phase and MUST be documented as
  Architecture Decision Records (ADRs).

## Development Workflow

- `main` is protected. All changes MUST go through pull requests.
- A pull request MAY be merged only when:
  - CI is green (lint, type checks and tests, including the coverage threshold), and
  - at least one team member has approved it.
- The independent reviewer-agent review (Principle III) and REQ-ID references (Principle I) are
  part of every pull request.

## Governance

- This constitution takes precedence over all other project practices. Where another document
  conflicts with it, this constitution wins.
- Amendments are made through a pull request approved by at least one team member.
- Versioning follows semantic versioning:
  - MAJOR: removal or backward-incompatible redefinition of a principle or governance rule.
  - MINOR: a new principle or section, or materially expanded guidance.
  - PATCH: clarifications, wording and typo fixes.
- Reviewers (human and agent) MUST check pull requests, specs and plans for compliance with
  this constitution. Any deviation MUST be justified explicitly in the plan's complexity or
  constitution-check section.
- AGENTS.md provides runtime guidance for coding agents and MUST be consistent with this
  constitution.

**Version**: 1.1.0 | **Ratified**: 2026-11-24 | **Last Amended**: 2026-11-27
