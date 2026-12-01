---
status: accepted
date: 2026-11-30
decision-makers: FEBio Web Platform team (5 members)
consulted: Claude Code (drafting agent)
informed: Course supervisors
---

# ADR-006: Enforce module boundaries with import-linter and Ruff

## Context and Problem Statement

The constitution requires a modular monolith with clearly separated modules, and allows only
the solver adapter to access FEBio (Principle V). With five people and several AI agents
writing code in parallel, conventions alone will erode. CI must fail and name the violation
when a module uses another module's internals or calls a solver directly (spec 001,
REQ-BF-050 to REQ-BF-053). How do we enforce these boundaries?

## Decision Drivers

1. Deterministic CI failure that names the offending import.
2. Low setup and maintenance effort.
3. Rules readable by humans and agents in one place.
4. Open-source licence that allows commercial use.

## Considered Options

- import-linter contracts + Ruff `banned-api`
- pytest-archon architecture tests
- Separate installable packages per module
- Convention and code review only

## Decision Outcome

Chosen option: **import-linter contracts + Ruff `banned-api`**.

Module layout convention: each module under `febio_platform/` has a **public surface**
(`__init__.py`, `schemas.py`, `router.py`) and an **`internal/`** subpackage for everything
else.

- **import-linter** (configured in `backend/pyproject.toml`):
  - one `forbidden` contract per module: no other module imports `<module>.internal`;
  - one `layers` contract: `febio_platform.app` (composition root) → feature modules →
    `febio_platform.core`; lower layers never import higher ones.
- **Ruff `banned-api`**: `subprocess`, `os.system`, `os.exec*` and `os.spawn*` are banned
  everywhere except `febio_platform/solver_adapter/`. FEBio is a command-line program, so
  starting a process is the only way to call it directly.
- **Architecture tests** inject one violation of each kind into a temporary copy of the
  package and assert the tools fail, so the contracts are proven to work.

### Consequences

- Good, because violations fail CI with a message naming the importing and imported module.
- Good, because all rules live in `pyproject.toml`, next to the code.
- Bad, because a new module needs a new `forbidden` contract; the module template in AGENTS.md
  includes this step, and an architecture test fails if a module has no contract.
- Bad, because import rules cannot catch every coupling (for example, two modules sharing a
  database table by name). Table ownership is documented per module and checked in review.

### Confirmation

- `uv run lint-imports` and `uv run ruff check` run in CI.
- `tests/architecture/` contains the seeded-violation tests (SC-006).

## Pros and Cons of the Options

### import-linter + Ruff banned-api

- Good, because it is purpose-built, fast and declarative (licences: BSD-2-Clause, MIT).
- Bad, because contracts are per module, which adds a little configuration per module.

### pytest-archon

- Good, because rules are written as tests in Python.
- Bad, because it has a smaller community, and rules are less visible than a config section.

### Separate packages per module

- Good, because boundaries are enforced by packaging itself.
- Bad, because it multiplies build and dependency configuration; too heavy for this team.

### Convention and review only

- Good, because there is nothing to set up.
- Bad, because nothing stops a violation from merging when reviewers miss it.

## More Information

- Spec: [specs/001-backend-foundation](../../specs/001-backend-foundation/spec.md); research R13;
  [contracts/solver-adapter.md](../../specs/001-backend-foundation/contracts/solver-adapter.md).
