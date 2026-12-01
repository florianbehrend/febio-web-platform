---
status: accepted
date: 2026-11-30
decision-makers: FEBio Web Platform team (5 members)
consulted: Claude Code (drafting agent)
informed: Course supervisors
---

# ADR-005: Python toolchain and CI quality gates

## Context and Problem Statement

The constitution requires CI to run lint, type checks and tests with at least 70% coverage
before merge, and forbids secrets in the repository. Five students and several AI agents need
the same Python version and dependency versions locally, in Docker and in CI. Which tools do
we use for Python versions, dependencies, linting, formatting, type checking, testing and
secret scanning?

## Decision Drivers

1. One reproducible environment for local, Docker and CI.
2. Fast feedback, so agents and humans run the checks often.
3. Each constitution gate covered by a standard tool.
4. Well known to AI agents; open-source licences that allow commercial use.

## Considered Options

- **Toolchain A**: Python 3.13, uv, Ruff (lint + format), mypy, pytest + pytest-cov, gitleaks
- **Toolchain B**: Python 3.13, Poetry, flake8 + black + isort, mypy, pytest + pytest-cov,
  detect-secrets

## Decision Outcome

Chosen option: **Toolchain A**.

| Concern            | Tool                                        | Licence     |
| ------------------ | ------------------------------------------- | ----------- |
| Python version     | 3.13 (installed by uv, base image `python:3.13-slim`) | PSF |
| Dependencies, lock | uv (`pyproject.toml` + `uv.lock`)           | MIT / Apache-2.0 |
| Lint + format      | Ruff                                        | MIT         |
| Type checks        | mypy, strict mode for `febio_platform`      | MIT         |
| Tests, coverage    | pytest, pytest-cov (`--cov-fail-under=70`)  | MIT         |
| HTTP tests         | httpx (FastAPI `TestClient`)                | BSD-3       |
| Secret scan        | gitleaks CLI from its container image       | MIT         |

CI runs in GitHub Actions (`.github/workflows/backend-ci.yml`).

### Consequences

- Good, because uv and Ruff are an order of magnitude faster than the alternatives, so full
  checks run in seconds.
- Good, because one `uv.lock` pins the same versions everywhere.
- Good, because Ruff replaces flake8, black and isort with one configuration, and its
  `banned-api` rule also enforces the solver boundary ([ADR-006](ADR-006-module-boundary-enforcement.md)).
- Bad, because mypy strict mode produces many errors on loosely typed code at first; this is
  accepted from day one so it never has to be retrofitted.
- Neutral, because the gitleaks GitHub Action needs a licence key for organisation accounts;
  we run the free CLI image directly instead.

### Confirmation

- CI fails on any Ruff, mypy, pytest, coverage or gitleaks error.
- `uv lock --check` in CI fails if `uv.lock` is out of date.

## Pros and Cons of the Options

### Toolchain A (uv, Ruff, mypy, pytest, gitleaks)

- Good, because it is current default practice in Python and very fast.
- Bad, because uv is newer than Poetry; some older tutorials do not cover it.

### Toolchain B (Poetry, flake8/black/isort, mypy, pytest, detect-secrets)

- Good, because every tool is long established.
- Bad, because five tools and configurations do the work of two, and checks are slower.

## More Information

- Spec: [specs/001-backend-foundation](../../specs/001-backend-foundation/spec.md); research R1, R14.
