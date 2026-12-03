# Implementation Plan: User Authentication

**Branch**: `004-user-auth` | **Date**: 2026-12-02 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/004-user-auth/spec.md`

**Status**: Approved (2026-12-02)

## Summary

Put a sign-in in front of the platform. The backend gets a new `identity` module with
accounts (Argon2id password hashes), server-side sessions whose random secret travels in an
`HttpOnly`, `SameSite=Strict` cookie, an 8-hour idle timeout and a 7-day lifetime, and
PostgreSQL-backed rate limiting of failed sign-ins. Every API router is protected by default
through `include_protected`. Only health and sign-in are public, and a start-up check plus a
contract test enforce this. Unsafe cross-site requests are refused by an `Origin` /
`Sec-Fetch-Site` check. Administrators manage accounts with
`python -m febio_platform.app.accounts` inside the API container. Security events are logged
without secrets. The Angular frontend gets an auth service, guards, a `401` interceptor, a
sign-in screen, a change-password screen and a toolbar account menu, all with Angular
Material on the same-origin API access defined by ADR-009.

## Technical Context

**Language/Version**: Python 3.13 (backend); TypeScript ~6.0 strict, Angular 22.3 (frontend)

**Primary Dependencies**: existing FastAPI, SQLAlchemy 2.0, Alembic, psycopg 3, Pydantic v2,
structlog (ADR-001, ADR-003, ADR-004); **new: argon2-cffi** (MIT,
[ADR-010](../../docs/adr/ADR-010-password-hashing.md)). Frontend: existing Angular, Angular
Material, `@angular/forms`; `openapi-typescript` (dev only, MIT) as decided in ADR-009. No
other new libraries.

**Storage**: PostgreSQL 17. New tables `account`, `user_session`, `sign_in_failure`
(migration `0002`). See [data-model.md](data-model.md).

**Testing**: pytest (unit, contract, architecture, integration with real PostgreSQL, e2e on
Compose), coverage ≥ 70 %; Vitest (≥ 70 %) and Playwright + axe for the frontend.

**Target Platform**: Linux containers (Docker Compose locally and in CI); current desktop
browsers (spec 002).

**Project Type**: Web application (`backend/` + `frontend/`)

**Performance Goals**: sign-in ≈ 50–100 ms server time (one Argon2id verification); session
check on protected requests ≤ 1 indexed query plus at most one write per minute per session;
failure timings within 20 % (SC-003).

**Constraints**: no secrets in git and no new secret settings; configuration only from
environment variables; database access synchronous (`def` endpoints, `session_scope()`);
errors as RFC 9457 via `ProblemError`; health stays public; licences allow commercial use.

**Scale/Scope**: tens of accounts; 4 new endpoints (`signIn`, `getSession`, `signOut`,
`changePassword`); 1 new backend module; 5 CLI sub-commands; 2 new screens, 3 auth building
blocks (service, guards, interceptor) and 1 toolbar menu in the frontend.

No open NEEDS CLARIFICATION items. All technical questions are resolved in
[research.md](research.md) (R1–R11).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Checked against constitution v1.1.0.

| # | Rule | Status | How this plan complies |
|---|------|--------|------------------------|
| I | Feature starts as a Spec Kit spec | ✅ Pass | [spec.md](spec.md), approved 2026-12-02 (commit `2b144c6`) |
| I | EARS requirements with unique REQ-IDs | ✅ Pass | `REQ-AU-001` … `REQ-AU-080` |
| I | Commits, tests, PRs reference REQ-IDs | ✅ Pass (planned) | Test names start with the REQ-ID (`test_req_au_040_...`); see [traceability](#requirement-to-test-traceability) |
| I | Behaviour change updates the spec in the same PR | ⚠️ Action required | Spec 001's assumption "No authentication: all endpoints are open" becomes false. This PR amends spec 001 (assumptions + an amendment note, like the REQ-BF-045 amendment) and the `.env.example` comment about the dummy job. Spec 003 is unmerged; whichever of 003 and 004 merges second updates spec 003's "no authentication yet" assumption |
| II | Acceptance tests from EARS criteria, written first | ✅ Pass (planned) | Tasks put each story's tests before its implementation; tests must fail first |
| II | Coverage ≥ 70 % enforced by CI | ✅ Pass | Existing gates in `backend-ci.yml` and `frontend-ci.yml` |
| II | Reference-case tests for simulation features | N/A | No simulation feature |
| III | Humans approve spec and plan | ✅ Pass | Spec and plan approved 2026-12-02 |
| III | Independent reviewer agent; same-repo branch | ✅ Pass (at PR time) | `004-user-auth` is a branch in this repository; Claude Code Review and Copilot run on the PR |
| III | AGENTS.md consistent with the constitution | ⚠️ Action required | AGENTS.md must gain the `identity` module, the rule "add routers only with `include_protected` / `include_public`" and how to create an account. Part of this feature's tasks |
| IV | AI features: propose-only, evals, guardrails, token logging | N/A | No AI features |
| V | Modular monolith with separated modules | ✅ Pass | New module `identity` with `internal/`, a `forbidden` contract, its own layer below the feature modules (research R9), and an entry in `MODULES` in `test_module_layout.py` |
| V | FEBio only through the solver adapter | ✅ Pass | Untouched |
| V | API-first; documented REST API with OpenAPI | ✅ Pass | 4 new operations in [contracts/openapi.yaml](contracts/openapi.yaml); `security` and `401` documented on every protected operation (REQ-AU-013); `backend/openapi.json` regenerated |
| TC | Backend Python, frontend TypeScript | ✅ Pass | |
| TC | Everything runs in Docker | ✅ Pass | Commands run in the API container; no new service |
| TC | Simulations only via job queue | ✅ Pass | No change; job endpoints become protected |
| TC | Open-source deps with commercial-use licences | ✅ Pass | argon2-cffi, argon2-cffi-bindings and cffi are MIT or MIT-0; pycparser is BSD-3-Clause |
| TC | Frameworks/libraries documented as ADRs | ✅ Pass | [ADR-010](../../docs/adr/ADR-010-password-hashing.md) (argon2-cffi) and [ADR-011](../../docs/adr/ADR-011-session-cookies.md) (session design), accepted with this plan on 2026-12-02. ADR-009, which the frontend part relies on, is still `proposed` on the unmerged spec 003 branch (see below) |
| WF | `main` protected; PR with green CI + 1 approval | ✅ Pass | Existing workflows. The backend CI e2e job must create an account before calling the job endpoints (see Implementation Order) |

**Dependency on unmerged work (honest gap)**: the frontend part follows ADR-009, but ADR-009
and its groundwork (`ApiClient`, generated `schema.d.ts`, dev proxy, nginx `/api/` proxy,
`frontend` Compose service) exist only on `feat/simulation-input-setup`. This is not a
constitution violation, but it is a sequencing risk. Resolution, in order of preference:

1. Spec 003 merges first; this branch rebases and reuses the groundwork.
2. Otherwise, this feature brings ADR-009 and its groundwork over exactly as specified there,
   and spec 003 rebases. Either way, there is only one API layer.

**Decision (2026-12-02): option 2 above ("Case B" in tasks.md).** This feature merges before spec 003. It brings over ADR-009
unchanged and builds its groundwork (tasks T030–T035); spec 003 rebases onto it and reuses
that groundwork instead of adding its own.

**Gate result (pre-research)**: PASS with two tracked actions (spec 001 amendment, AGENTS.md
update) that are part of this feature's tasks, not deferred. ADR-010 and ADR-011 were accepted
with the plan.

**Re-check after Phase 1 design**: PASS. The design adds one runtime library (argon2-cffi,
ADR-010) and no secret settings. The data model, contracts and quickstart stay within the rules
above. `identity` gets its own layer instead of being a sibling feature. This is explained in
research R9; it does not weaken a boundary, because features may only import `identity`'s
public surface. No entries are needed in Complexity Tracking.

## Project Structure

### Documentation (this feature)

```text
specs/004-user-auth/
├── spec.md                          # Approved specification
├── plan.md                          # This file
├── research.md                      # Phase 0: decisions R1–R11
├── data-model.md                    # Phase 1: account, user_session, sign_in_failure; states; password rules
├── quickstart.md                    # Phase 1: run and validation guide
├── contracts/
│   ├── openapi.yaml                 # New HTTP operations + security scheme
│   ├── identity-module.md           # Public interface of febio_platform.identity
│   ├── account-cli.md               # Account administration commands
│   ├── configuration-and-logs.md    # New environment variables and log events
│   └── ui-screens.md                # Frontend routes, guards, screens and messages
├── checklists/requirements.md       # Spec quality checklist
└── tasks.md                         # Phase 2 (/speckit-tasks, not created here)
```

### Source Code (repository root)

```text
.env.example                          # + SESSION_*, SIGN_IN_* (SESSION_COOKIE_SECURE=false)
README.md                             # + "Create the first account" (REQ-AU-072)
AGENTS.md                             # + identity module, include_protected rule, account command
docs/adr/ADR-010-password-hashing.md  # new (accepted)
docs/adr/ADR-011-session-cookies.md   # new (accepted)
specs/001-backend-foundation/spec.md  # amendment: endpoints are no longer open
specs/001-backend-foundation/contracts/configuration-and-logs.md  # + new variables and events

backend/
├── Dockerfile                        # CMD + --proxy-headers
├── pyproject.toml                    # + argon2-cffi; identity in layers; forbidden contract for identity.internal
├── uv.lock
├── openapi.json                      # regenerated
├── migrations/versions/0002_create_identity_tables.py
├── src/febio_platform/
│   ├── app/
│   │   ├── main.py                   # include_protected / include_public, CrossSiteRequestMiddleware,
│   │   │                             # assert_all_routes_protected, init_password_hashing in lifespan
│   │   └── accounts.py               # new: python -m febio_platform.app.accounts (argparse)
│   ├── core/
│   │   ├── config.py                 # + session and rate-limit settings, validation
│   │   └── errors.py                 # + titles for 401, 403, 429; optional response headers on ProblemError
│   └── identity/                     # new module
│       ├── __init__.py               # docstring + public API (contracts/identity-module.md)
│       ├── schemas.py                # SignInRequest, ChangePasswordRequest, AccountView, SessionView, ...
│       ├── router.py                 # public_router (sign-in), router (session, sign-out, password)
│       └── internal/
│           ├── __init__.py
│           ├── models.py             # Account, UserSession, SignInFailure ORM models
│           ├── passwords.py          # Argon2id hasher, dummy hash, password rules
│           ├── tokens.py             # secret generation, SHA-256, cookie set/clear
│           ├── sessions.py           # create / validate / end sessions
│           ├── rate_limit.py         # count, record and clean failures; Retry-After
│           ├── accounts.py           # create, set-password, (de)activate, list, change password
│           ├── dependencies.py       # require_session, current_account
│           ├── protection.py         # include_protected/public, assert_all_routes_protected
│           ├── csrf.py               # CrossSiteRequestMiddleware
│           └── errors.py             # DuplicateSignInName, AccountNotFound, PasswordRuleViolation, ...
└── tests/
    ├── conftest.py                   # + authenticated_client fixture (overrides require_session)
    ├── unit/                         # passwords, tokens, rate-limit maths, settings, CLI parsing, log redaction
    ├── contract/                     # 004 openapi.yaml vs generated; public set; 401 before 422; cookie attributes
    ├── architecture/                 # MODULES += identity; route-protection start-up check
    ├── integration/                  # sign-in, sessions, revocation, limits, CLI, timing (SC-003)
    └── e2e/                          # existing smoke tests sign in first; auth smoke test

frontend/
├── proxy.conf.json                   # from ADR-009 (if not already on main); changeOrigin: false
├── nginx.conf                        # from ADR-009: /api/ proxy with Host $host
└── src/app/
    ├── app.config.ts                 # provideHttpClient(withInterceptors([authInterceptor]))
    ├── app.routes.ts                 # /sign-in (guestGuard), /account/password, authGuard on all others
    ├── app.html / app.ts             # toolbar account menu
    ├── core/api/                     # from ADR-009: ApiClient, generated schema.d.ts
    ├── core/auth/
    │   ├── auth.service.ts (+ .spec.ts)
    │   ├── auth.guard.ts / guest.guard.ts (+ .spec.ts)
    │   ├── auth.interceptor.ts (+ .spec.ts)
    │   ├── return-url.ts (+ .spec.ts)
    │   └── account-menu/account-menu.ts (+ .spec.ts)
    └── pages/
        ├── sign-in/ (sign-in.ts, .html, .scss, .spec.ts)
        └── change-password/ (change-password.ts, .html, .scss, .spec.ts)
frontend/e2e/auth.spec.ts             # Playwright with the API stubbed by page.route
```

**Structure Decision**: The existing web-application layout (`backend/` + `frontend/`). The
backend adds one module, `identity`, in a layer of its own between the feature modules and
`core` (research R9). Account commands live in `app`, like `export_openapi`, because they are
an entry point. The frontend adds `core/auth/` for app-wide auth logic and two routed pages,
following spec 002's `core/` + `pages/` convention.

## Design Overview

### Request flow

```text
browser ── same-origin /api/... (cookie febio_session) ──▶ api
  RequestContextMiddleware        request ID, http_request log (unchanged)
  CrossSiteRequestMiddleware      unsafe method + foreign Origin / Sec-Fetch-Site → 403
  router dependency               protected route? → require_session
        no / ended / expired session → 401 Problem + clear cookie
        valid → request.state.account; last_seen_at refreshed if > 60 s old
  endpoint                        as before
```

### Sign-in

```text
POST /api/v1/auth/session {sign_in_name, password}
  normalise name → name_key = sha256(name)
  failures(name_key, window) ≥ 5 or failures(address, window) ≥ 20 → 429 + Retry-After   (no hash check)
  look up account (DB down → 503, not counted)
  verify password against the account hash, or against the dummy hash if unknown   (always exactly one verification)
  unknown / wrong / deactivated → insert sign_in_failure → 401 "Sign-in failed"
  ok → new secret, insert user_session(token_hash, expires_at = now + 7 d), last_sign_in_at = now,
       rehash if needed → 200 SessionView + Set-Cookie
```

### Protection by default

`create_app` adds routers only through `include_protected` / `include_public`, then calls
`assert_all_routes_protected(app)`. A contract test asserts that the operations without
`security` in the generated OpenAPI description are exactly `{getHealth, signIn}`
(research R6).

### Compose and CI

- No new service. `.env.example` sets `SESSION_COOKIE_SECURE=false` and default limits.
- Backend e2e (CI): after `docker compose up`, a fixture creates a test account with
  `docker compose exec -T api ... create --password-stdin`, using a random password generated
  per run (never stored in the repository, REQ-AU-071), and signs in with `httpx.Client`.
- Integration tests create accounts through `identity`'s public functions.

## Requirement-to-Test Traceability

Tests are written before the code they cover (Principle II). Test names or docstrings start
with the REQ-ID.

| Requirements | Test layer | What the tests check |
|---|---|---|
| REQ-AU-001, 004, 005 | integration | Valid sign-in → 200 + cookie; name with different case and spaces works; each sign-in issues a new secret; an old cookie sent along with the sign-in is not reused |
| REQ-AU-002, 003 | contract, integration | Unknown, wrong and deactivated give byte-identical bodies (minus `request_id`/`instance`) and headers; 50 attempts each, medians within 20 % (SC-003) |
| REQ-AU-006 | unit | Account store raises `OperationalError` → 503 and no failure row is recorded |
| REQ-AU-010, 011 | contract, architecture | Every protected operation without a cookie → 401 Problem and no side effect; a test router added with plain `include_router` makes `create_app` raise |
| REQ-AU-012, 013 | contract | Operations without `security` == `{getHealth, signIn}`; every protected operation documents 401; the 004 design contract is satisfied |
| REQ-AU-014 | unit | POST with a foreign `Origin` or `Sec-Fetch-Site: cross-site` → 403; same-origin, `none` or no headers → passes; GET is never blocked |
| REQ-AU-015 | contract | `GET /auth/session` returns only `sign_in_name`, `display_name`, `expires_at`, `idle_timeout_seconds` |
| REQ-AU-020 – 024 | integration | Cookie survives (Max-Age set); `last_seen_at` moved back past the idle timeout → 401 + `session_ended(idle_timeout)`; `expires_at` passed → `max_lifetime`; sign-out ends only that session; deactivate / set-password end all |
| REQ-AU-025, 026 | contract, integration | `Set-Cookie` has HttpOnly, SameSite=Strict, Path=/api and Secure (when on); stored `token_hash` ≠ secret; password hash starts with `$argon2id$` |
| REQ-AU-027, 043, 070 | unit | Settings read from env; defaults; max ≥ idle validation; invalid values exit with the variable name |
| REQ-AU-028, 029 | integration | Change keeps the current session and ends the others; wrong current → 403, nothing changed, failure counted; rule violation → 422 on `new_password` |
| REQ-AU-030 – 035, 037 | frontend unit + e2e | Guards, interceptor (not on sign-in), return-URL validation incl. `//evil`, toolbar menu, sign-out navigation, guest guard, change-password messages |
| REQ-AU-036 | frontend unit + e2e (axe) | Messages per status; WCAG AA in both themes |
| REQ-AU-040 – 042 | integration | 5 failures → 6th refused without verification (hasher spy not called), `Retry-After` correct; works again after the window; unknown names identical; 20 per address |
| REQ-AU-044 | integration | Two app instances (two `TestClient`s, one database) share the counts |
| REQ-AU-050 – 055 | unit (parsing), integration | Each command; duplicates in any case; rule messages; no password option exists; `list` columns; exit codes; no registration endpoint in the OpenAPI description |
| REQ-AU-060 – 065 | unit, integration | One event per action with the listed fields; unknown name not logged; all captured logs of a run contain no test password or secret (SC-007) |
| REQ-AU-071 | e2e, review | CI creates its own account with a random password; gitleaks clean |
| REQ-AU-072 | review, SC-009 | README section walked through by a second team member |
| REQ-AU-080 | CI | Existing gates green, coverage ≥ 70 % in both CIs |

## Implementation Order (input for `/speckit-tasks`)

1. **Setup**: decide the ADR-009 groundwork case (see the Constitution Check). Add
   `argon2-cffi` to `pyproject.toml` and `uv.lock`, the settings plus `.env.example` and the
   configuration contract, the `identity` module skeleton, import-linter contracts (layer and
   forbidden), `MODULES`, and migration `0002`.
2. **Foundation**: models, password hashing and rules, token and cookie helpers,
   `require_session`, `include_protected` / `include_public`, `assert_all_routes_protected`,
   `CrossSiteRequestMiddleware`, error titles; `authenticated_client` fixture so existing tests
   stay green; e2e sign-in fixture.
3. **US2 (P1, API protection)** before US1, because it is the security boundary: protect all
   routers, contract tests for the public set and `401`.
4. **US1 (P1, sign-in)**: sign-in endpoint with identical failures and dummy-hash timing;
   frontend auth service, guards, interceptor, return URL, sign-in screen.
5. **US3 (P1, sessions, sign-out, change password)**: session validation (idle/max), sign-out,
   `GET` session, change password; toolbar menu and change-password screen.
6. **US4 (P2, account commands)**: `app/accounts.py` and the account functions; README section.
7. **US5 (P2, rate limiting)**: `sign_in_failure`, limits, `429` + `Retry-After`; frontend
   message.
8. **US6 (P3, logging)**: events, redaction test over the whole run.
9. **Polish**: regenerate `openapi.json` (and `schema.d.ts`); amend spec 001; update AGENTS.md;
   run the quickstart walk-through with a second team member
   (SC-009).

The account commands (US4) are needed to test US1 by hand. The automated tests of US1 create
accounts through the public functions, so US4's CLI can still come later.

## Risks

| Risk | Mitigation |
|---|---|
| Spec 003 and this feature both add Alembic revision `0002` and touch `app/main.py`, `compose.yaml` and the frontend API layer | Whoever merges second re-points `down_revision` and rebases; `alembic check` and CI catch mistakes. Coordinate with the spec 003 owner before the tasks phase |
| Existing tests and e2e tests start failing with 401 | The foundation phase adds `authenticated_client` and the e2e sign-in fixture before protection is switched on |
| Behind the nginx proxy, all users share one client address | `--proxy-headers`; Compose pins the proxy to `PROXY_ADDRESS` (default `10.231.250.10`) and sets `FORWARDED_ALLOW_IPS` to exactly that address; nginx overwrites `X-Forwarded-For`; e2e test `tests/e2e/test_client_address.py` (research R5) |
| `SESSION_COOKIE_SECURE=false` leaks into a deployment | Default is `true`; only `.env.example` sets `false`, with a comment; the startup log shows the value |
| Argon2's 64 MiB per verification under a sign-in flood | Rate limits refuse before verification; tens of users |
| Timing test (SC-003) is flaky on shared CI runners | Compare medians of 50 attempts each, with a 20 % tolerance; integration marker only |
| Users lose unsaved input when their session expires | Accepted in the spec (edge cases); the 8-hour idle timeout makes it rare |

## Complexity Tracking

No constitution violations to justify.
