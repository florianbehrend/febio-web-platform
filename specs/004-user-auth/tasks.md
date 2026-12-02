---

description: "Task list for the User Authentication feature"
---

# Tasks: User Authentication

**Input**: Design documents from `specs/004-user-auth/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: Required. Constitution Principle II says acceptance tests come from the spec's EARS
criteria and are written **before** the code they cover. In every phase, write the test tasks
first, run them and confirm they **fail** before starting the implementation tasks. Test
function names (Python) start with the REQ-ID (`def test_req_au_010_...`); Vitest and
Playwright test titles start with it (`it('REQ-AU-031: ...')`).

**Organization**: Tasks are grouped by user story. Inside each story, backend tests come first,
then backend implementation, then frontend tests and frontend implementation.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel: different files, no dependency on an unfinished task. Tasks
  that touch only `backend/` and tasks that touch only `frontend/` are independent of each
  other once the API contract they share exists, so they are marked `[P]` where that holds.
- **[Story]**: Which user story the task belongs to (US1–US6, see spec.md)
- Paths are relative to the repository root. Backend code is in
  `backend/src/febio_platform/`, backend tests in `backend/tests/`, frontend code in
  `frontend/src/app/`.

## Rules that apply to every task

- Follow [research.md](research.md) R1–R11, ADR-010 (argon2-cffi) and ADR-011 (session
  cookies). Do not add any other dependency without a new ADR.
- Module rules (ADR-006, AGENTS.md): public surface of `identity` = `__init__.py`,
  `schemas.py`, `router.py`; everything else in `identity/internal/`. No other module imports
  `identity.internal`.
- Database access is synchronous: endpoints are `def`, use `core.db.session_scope()`.
- Errors are `core.errors.ProblemError`; the response body is RFC 9457.
- Never log, return or store in clear text a password, password hash or session secret
  (REQ-AU-064). Never log the sign-in name of an unknown account (REQ-AU-061).
- Use `structlog.get_logger(__name__)`; never `print` (the CLI writes user output with
  `sys.stdout.write` / `sys.stderr.write`).
- Every commit message names the REQ-IDs it implements.
- After any API change, run `uv run python -m febio_platform.app.export_openapi > openapi.json`
  in `backend/`.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Dependency, module skeleton, boundaries and configuration.

- [X] T001 **Decided 2026-12-02: Case B** (this feature merges first). Decide the ADR-009 groundwork case with the owner of `feat/simulation-input-setup` and record it in the "Dependency on unmerged work" paragraph of `specs/004-user-auth/plan.md`: **Case A**: spec 003 is merged into `main` first. Rebase `004-user-auth` onto `main` and skip T030–T035. **Case B**: this feature merges first. Do T030–T035
- [X] T002 Add `argon2-cffi>=23.1` to `[project].dependencies` in `backend/pyproject.toml` and run `uv lock` in `backend/` to update `backend/uv.lock` (ADR-010)
- [X] T003 Update the import-linter configuration in `backend/pyproject.toml` (research R9). Change the layers contract to `["febio_platform.app", "febio_platform.jobs : febio_platform.solver_adapter : febio_platform.projects : febio_platform.geometry : febio_platform.simulation_setup : febio_platform.results", "febio_platform.identity", "febio_platform.core"]`. Add a `forbidden` contract "identity.internal is private to identity" with `allow_indirect_imports = true`, `source_modules` = jobs, solver_adapter, projects, geometry, simulation_setup, results, core, app and `forbidden_modules = ["febio_platform.identity.internal"]`. Add `"febio_platform.identity"` to `source_modules` of the six existing forbidden contracts
- [X] T004 [P] Create the `identity` module skeleton: `backend/src/febio_platform/identity/__init__.py` with a docstring stating its purpose ("accounts, sessions and sign-in; the only module that knows about authentication") and pointing to `specs/004-user-auth/contracts/identity-module.md`; empty `backend/src/febio_platform/identity/schemas.py` and `backend/src/febio_platform/identity/router.py` with module docstrings; empty `backend/src/febio_platform/identity/internal/__init__.py`
- [X] T005 [P] Add `"identity"` to `MODULES` in `backend/tests/architecture/test_module_layout.py`
- [X] T006 [P] Add `"--proxy-headers"` to the `CMD` in `backend/Dockerfile` (research R5)
- [X] T007 [P] Add to `.env.example`, under the backend block, with a comment line each: `SESSION_IDLE_TIMEOUT_SECONDS=28800`, `SESSION_MAX_LIFETIME_SECONDS=604800`, `SESSION_COOKIE_SECURE=false` (comment: "plain HTTP on localhost only; keep true in any deployment"), `SIGN_IN_MAX_FAILURES_PER_NAME=5`, `SIGN_IN_MAX_FAILURES_PER_ADDRESS=20`, `SIGN_IN_FAILURE_WINDOW_SECONDS=900`. Replace the dummy-job comment "(no authentication yet)" with "The dummy job endpoint is off by default; on for local dev and CI. It requires sign-in like every endpoint."
- [X] T008 [P] Copy the seven rows of "New environment variables" from `specs/004-user-auth/contracts/configuration-and-logs.md` into the variables table of `specs/001-backend-foundation/contracts/configuration-and-logs.md`, adding the validation sentence (all integers ≥ 1; max lifetime ≥ idle timeout)

**Checkpoint**: `uv sync`, `uv run lint-imports` and `uv run pytest tests/architecture` pass (the new module is empty but correctly fenced).

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Tables, password hashing, session secrets, the session dependency, route
protection helpers, test fixtures and the frontend API groundwork. Every user story needs
these.

**⚠️ CRITICAL**: No user story work starts before this phase is complete.

### Tests for the foundation (write first, see them fail)

- [X] T009 [P] Write `backend/tests/unit/test_auth_settings.py`: `test_req_au_027_session_settings_default_8h_idle_and_7d_lifetime` (28800 and 604800), `test_req_au_027_session_settings_read_from_environment`, `test_req_au_027_max_lifetime_below_idle_timeout_exits_naming_variable` (exit code 2 and stderr names `SESSION_MAX_LIFETIME_SECONDS`), `test_req_au_043_rate_limit_settings_default_5_20_900`, `test_req_au_025_session_cookie_secure_defaults_to_true`, `test_req_au_070_auth_settings_add_no_secret_fields` (none of the new fields is `SecretStr`, and `safe_dump()` shows them)
- [X] T010 [P] Write `backend/tests/unit/test_passwords.py`: `test_req_au_052_password_with_11_characters_is_too_short`, `test_req_au_052_password_with_12_characters_is_accepted`, `test_req_au_052_password_with_129_characters_is_too_long`, `test_req_au_052_password_equal_to_sign_in_name_in_any_case_is_rejected`, `test_req_au_052_length_counts_unicode_code_points` (12 × "ä" is accepted), `test_req_au_052_rule_messages_match_data_model` (the exact messages: "The password must have at least 12 characters.", "The password must have at most 128 characters.", "The password must not be the sign-in name."), `test_req_au_026_hash_is_argon2id_phc_string` (starts with `$argon2id$`), `test_req_au_026_verify_accepts_right_and_rejects_wrong_password`, `test_req_au_003_dummy_verification_always_fails`
- [X] T011 [P] Write `backend/tests/unit/test_session_tokens.py`: `test_req_au_005_each_new_secret_is_different` (1000 secrets, all distinct, each ≥ 43 URL-safe characters), `test_req_au_026_stored_hash_is_32_bytes_and_not_the_secret`, `test_req_au_025_cookie_is_httponly_samesite_strict_path_api_with_max_age`, `test_req_au_025_cookie_has_secure_only_when_setting_is_true`, `test_req_au_010_clearing_cookie_sets_max_age_0`
- [X] T012 [P] Write `backend/tests/architecture/test_route_protection.py`: `test_req_au_011_router_added_without_helper_makes_create_app_fail` (a test router with one `def` route added with plain `app.include_router` inside a patched `create_app`; `assert_all_routes_protected` raises `RuntimeError` naming the route path), `test_req_au_011_every_api_route_of_the_app_is_protected_or_public`, `test_req_au_012_public_operation_ids_are_exactly_get_health_and_sign_in` (`PUBLIC_OPERATION_IDS == {"getHealth", "signIn"}`)
- [X] T013 [P] Write `backend/tests/unit/test_problem_error_headers.py`: `test_req_au_010_problem_error_can_carry_response_headers` (for example `Retry-After` and `Set-Cookie`), `test_req_au_010_titles_exist_for_401_403_429` ("Unauthorized", "Forbidden", "Too Many Requests" in `_TITLES`)

### Backend implementation for the foundation

- [X] T014 Add to `Settings` in `backend/src/febio_platform/core/config.py`: `session_idle_timeout_seconds: PositiveInt = 28800`, `session_max_lifetime_seconds: PositiveInt = 604800`, `session_cookie_secure: bool = True`, `sign_in_max_failures_per_name: PositiveInt = 5`, `sign_in_max_failures_per_address: PositiveInt = 20`, `sign_in_failure_window_seconds: PositiveInt = 900`. Extend the `model_validator` so that `session_max_lifetime_seconds < session_idle_timeout_seconds` raises "SESSION_MAX_LIFETIME_SECONDS must not be smaller than SESSION_IDLE_TIMEOUT_SECONDS" (REQ-AU-027, REQ-AU-043, REQ-AU-070)
- [X] T015 [P] Extend `backend/src/febio_platform/core/errors.py`: add `headers: Mapping[str, str] | None = None` to `ProblemError.__init__`, apply them in the `ProblemError` handler's `JSONResponse`, and add `401: "Unauthorized"`, `403: "Forbidden"`, `429: "Too Many Requests"` to `_TITLES`
- [X] T016 [P] Create the ORM models in `backend/src/febio_platform/identity/internal/models.py` on `core.db.Base`, exactly as in [data-model.md](data-model.md). **`Account`** (`account`): `id` uuid PK `pk_account`; `sign_in_name` text not null unique `uq_account_sign_in_name`; `display_name` text not null; `password_hash` text not null; `is_active` boolean not null server default `true`; `created_at`, `updated_at`, `password_changed_at` timestamptz not null server default `now()`; `last_sign_in_at` timestamptz null; checks `ck_account_sign_in_name_normalised` "`sign_in_name = lower(btrim(sign_in_name))`", `ck_account_sign_in_name_length` "`char_length(sign_in_name) BETWEEN 3 AND 254`", `ck_account_display_name_length` "`char_length(display_name) BETWEEN 1 AND 100`". **`UserSession`** (`user_session`): `id` uuid PK; `account_id` uuid FK → `account.id` `ON DELETE CASCADE`; `token_hash` bytea not null unique `uq_user_session_token_hash`; `created_at`, `last_seen_at` timestamptz not null default `now()`; `expires_at` timestamptz not null; `ended_at` timestamptz null; `end_reason` text null; checks `ck_user_session_token_hash_length` "`octet_length(token_hash) = 32`", `ck_user_session_end_reason` "`end_reason IS NULL OR end_reason IN ('signed_out','idle_timeout','max_lifetime','account_deactivated','password_set','password_changed')`", `ck_user_session_ended_consistent` "`(ended_at IS NULL) = (end_reason IS NULL)`"; partial index `ix_user_session_open_by_account` on `(account_id)` `WHERE ended_at IS NULL`. **`SignInFailure`** (`sign_in_failure`): `id` bigint identity PK; `name_key` bytea not null (32 bytes); `client_address` text not null; `attempted_at` timestamptz not null default `now()`; indexes `ix_sign_in_failure_name_key_time` (`name_key`, `attempted_at`), `ix_sign_in_failure_address_time` (`client_address`, `attempted_at`), `ix_sign_in_failure_time` (`attempted_at`). Make sure Alembic's `env.py` imports these models so that autogenerate and `alembic check` see them
- [X] T017 Create `backend/migrations/versions/0002_create_identity_tables.py` (revision `"0002"`, `down_revision = "0001"`) that creates the three tables, constraints and indexes from T016, with a `downgrade()` that drops them in reverse order. Verify with `uv run alembic upgrade head && uv run alembic check` against a local database (depends on T016)
- [X] T018 [P] Extend `clean_db` in `backend/tests/integration/conftest.py` to run `TRUNCATE TABLE job, sign_in_failure, user_session, account` after each test
- [X] T019 [P] Implement `backend/src/febio_platform/identity/internal/passwords.py`: a module-level `argon2.PasswordHasher()` with library defaults; `hash_password(SecretStr) -> str`, `verify_password(hash, SecretStr) -> bool` (catch `VerifyMismatchError`, `InvalidHashError`), `needs_rehash(hash) -> bool`, `init_password_hashing()` (computes and caches the dummy hash of a random value), `verify_dummy(SecretStr) -> None` (always performs one verification); `check_password_rules(password: SecretStr, sign_in_name: str) -> None`, raising `PasswordRuleViolation(rule_id, message)` with the rule IDs `too_short` (< 12 code points), `too_long` (> 128), `same_as_sign_in_name` (casefold equal) and the exact messages from data-model.md (REQ-AU-026, REQ-AU-052)
- [X] T020 [P] Implement `backend/src/febio_platform/identity/internal/tokens.py`: `COOKIE_NAME = "febio_session"`; `new_secret() -> str` (`secrets.token_urlsafe(32)`); `hash_secret(str) -> bytes` (SHA-256 digest, 32 bytes); `set_session_cookie(response, secret, max_age, secure)` with `httponly=True`, `samesite="strict"`, `path="/api"`; `clear_session_cookie(response, secure)` with the same attributes and `max_age=0`; `clear_cookie_header(secure) -> str` that returns the `Set-Cookie` header value for use in `ProblemError(headers=...)` (REQ-AU-005, REQ-AU-025, REQ-AU-026)
- [X] T021 [P] Implement the identity errors in `backend/src/febio_platform/identity/internal/errors.py`: `DuplicateSignInName`, `AccountNotFound`, `PasswordRuleViolation(rule_id: str, message: str)`, `InvalidAccountField(field: str, message: str)` (contracts/identity-module.md)
- [X] T022 Implement `backend/src/febio_platform/identity/internal/accounts.py` with `normalise_sign_in_name(str) -> str` (strip, then `casefold()`) and `create_account(sign_in_name, display_name, password: SecretStr) -> AccountRecord`. It validates the sign-in name ("3–254 characters; no control characters" → `InvalidAccountField("sign_in_name", ...)`), the display name (trimmed, "1–100 characters; no control characters" → `InvalidAccountField("display_name", ...)`) and the password rules (T019). It raises `DuplicateSignInName` if the normalised name exists, stores `hash_password(...)` and returns an `AccountRecord` (REQ-AU-004, REQ-AU-051). Depends on T016, T019, T021
- [X] T023 Implement `backend/src/febio_platform/identity/internal/sessions.py`: `create_session(db, account_id, settings) -> tuple[secret, UserSession]` (stores `hash_secret(secret)`, `expires_at = now + session_max_lifetime_seconds`); `find_valid_session(db, secret) -> CurrentAccount | None` (joins `account`; valid when the row exists, `ended_at IS NULL` and `account.is_active`; idle and lifetime checks come in US3, T064); `end_session(db, session_id, reason) -> bool` and `end_all_sessions(db, account_id, reason, except_session_id=None) -> int`, both as one conditional `UPDATE ... SET ended_at = now(), end_reason = :reason WHERE ended_at IS NULL` (data-model.md state machine). Depends on T016, T020
- [X] T024 Implement `backend/src/febio_platform/identity/internal/dependencies.py`: a module-level `APIKeyCookie(name="febio_session", auto_error=False, scheme_name="sessionCookie")`; a `def require_session(request: Request, secret: Annotated[str | None, Depends(cookie_scheme)]) -> CurrentAccount` that opens `session_scope()`, calls `find_valid_session` and stores the result on `request.state.account`, or raises `ProblemError(401, "Not authenticated", "Sign in to use this endpoint.", headers={"Set-Cookie": clear_cookie_header(...)})`; and `current_account(request) -> CurrentAccount` (REQ-AU-010). Depends on T015, T023
- [X] T025 Implement `backend/src/febio_platform/identity/internal/protection.py`: `PUBLIC_OPERATION_IDS = frozenset({"getHealth", "signIn"})`; `include_protected(app, router)` = `app.include_router(router, dependencies=[Depends(require_session)], responses=problem_responses(401))`; `include_public(app, router)` (raises `ValueError` if any route's `operation_id` is not in `PUBLIC_OPERATION_IDS`); `assert_all_routes_protected(app)`, which raises `RuntimeError` listing each `APIRoute` whose dependant tree does not contain `require_session` and whose `operation_id` is not public (research R6, REQ-AU-011, REQ-AU-012). Depends on T024
- [X] T026 Add `CurrentAccount` (`account_id: UUID`, `sign_in_name`, `display_name`, `session_id: UUID`) and `AccountRecord` (`sign_in_name`, `display_name`, `is_active`, `created_at`, `last_sign_in_at: datetime | None`) to `backend/src/febio_platform/identity/schemas.py`, and export the public API from `backend/src/febio_platform/identity/__init__.py`: `require_session`, `current_account`, `include_protected`, `include_public`, `PUBLIC_OPERATION_IDS`, `assert_all_routes_protected`, `init_password_hashing`, `create_account`, the four errors and both schemas (contracts/identity-module.md). Depends on T022–T025
- [X] T027 Add test fixtures. In `backend/tests/conftest.py`: `authenticated_client`, a `TestClient` whose app overrides `require_session` with a fixed `CurrentAccount`. In `backend/tests/integration/conftest.py`: `make_account(sign_in_name="anna@example.com", password=...)` (calls `identity.create_account`) and `signed_in_client`, a `TestClient` with a real session cookie created through `create_session` until the sign-in endpoint exists. Test passwords are module constants that the redaction test (T088) searches for. Depends on T026
- [X] T028 Add the `create` sub-command to a new `backend/src/febio_platform/app/accounts.py` (entry point `python -m febio_platform.app.accounts`, `argparse`). Options `--sign-in-name`, `--display-name` and `--password-stdin`. The password comes from one stdin line with `--password-stdin`, otherwise from `getpass` asked twice; with no terminal and no `--password-stdin` it exits 2. It calls `identity.create_account` and prints "Account <name> created." Exit codes: 0 ok; 1 `DuplicateSignInName`, `PasswordRuleViolation`, `InvalidAccountField` or a prompt mismatch, with "Error: <message>" on stderr; 2 usage or configuration; 3 database unreachable (contracts/account-cli.md). The other sub-commands come in US4. Depends on T026
- [X] T029 Add `backend/tests/e2e/conftest.py`: a session-scoped fixture that generates a random password (`secrets.token_urlsafe(24)`) and creates the account `e2e-<random>@example.com` by running `docker compose exec -T api python -m febio_platform.app.accounts create ... --password-stdin` from the repository root (via `subprocess`, which tests may use). Add an `e2e_client` fixture returning an `httpx.Client` that has signed in through `POST /api/v1/auth/session` (REQ-AU-071). Depends on T028; the fixture is first used in T038

### Frontend groundwork (ADR-009; required, because T001 decided Case B)

- [X] T030 [P] Case B only: copy `docs/adr/ADR-009-frontend-api-access.md` unchanged from `origin/feat/simulation-input-setup` into `docs/adr/`
- [X] T031 [P] Case B only: add `openapi-typescript` (dev, MIT) to `frontend/package.json` with the scripts `"api:generate": "openapi-typescript ../backend/openapi.json -o src/app/core/api/schema.d.ts"` and `"api:check"` (regenerate, then `git diff --exit-code src/app/core/api/schema.d.ts`). Add `npm run api:check` to `"check"` and generate `frontend/src/app/core/api/schema.d.ts`
- [X] T032 [P] Case B only: create `frontend/proxy.conf.json` (`{"/api": {"target": "http://localhost:8000", "secure": false, "changeOrigin": false}}`, research R2) and reference it as `proxyConfig` of the `serve` target in `frontend/angular.json`
- [X] T033 [P] Case B only: add `location /api/ { proxy_pass ${API_UPSTREAM}; proxy_set_header Host $host; proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for; proxy_set_header X-Forwarded-Proto $scheme; }` to `frontend/nginx.conf`, turning it into an nginx template with `API_UPSTREAM` defaulting to `http://api:8000` in `frontend/Dockerfile` (ADR-009)
- [X] T034 Case B only: create `frontend/src/app/core/api/api-client.ts`, the thin `ApiClient` from ADR-009 that wraps `HttpClient` with typed methods using `paths` from `schema.d.ts`, so components never build URLs, with `frontend/src/app/core/api/api-client.spec.ts`
- [X] T035 Case B only: add a `frontend` service to `compose.yaml` (build `./frontend`, `ports: ["4200:8080"]`, `depends_on: api`, `environment: API_UPSTREAM: http://api:8000`) and the matching rows to `README.md`

**Checkpoint**: All foundation tests (T009–T013) pass, `alembic check` is clean, existing tests still pass (protection is not switched on yet), and on Case B `npm run check` passes with the new API layer.

---

## Phase 3: User Story 2 — The API refuses requests without a signed-in user (Priority: P1) 🔒

**Goal**: Every API endpoint except health, the API description and the docs page refuses
requests without a valid session with a `401` Problem, and unsafe cross-site requests are refused.
This story goes first because it is the security boundary (plan, Implementation Order).

**Independent Test**: Call every operation in the generated OpenAPI description without a
cookie. All except `getHealth` answer `401` Problem; the API description and docs page answer
`200`. With a valid session (`authenticated_client`), the job endpoints behave as in spec 001.

### Tests for User Story 2 (write first, see them fail) ⚠️

- [X] T036 [P] [US2] Write `backend/tests/contract/test_api_protection.py`: `test_req_au_010_every_protected_operation_without_cookie_returns_401_problem` (parametrised over all operations of `create_app(make_settings()).openapi()` except public ones, with path parameters filled with a valid UUID; asserts status 401, `application/problem+json`, title "Not authenticated"), `test_req_au_010_rejected_request_performs_no_action` (patch `jobs` submit; assert not called), `test_req_au_010_health_openapi_and_docs_stay_public`, `test_req_au_010_401_comes_before_422_for_invalid_body`, `test_req_au_010_unknown_or_ended_cookie_is_cleared_in_401_response` (`Set-Cookie` with `Max-Age=0`), `test_req_au_012_operations_without_security_are_exactly_public_set` (operations without a `security` entry ⊆ `{getHealth, signIn}` and include `getHealth`), `test_req_au_013_every_protected_operation_documents_session_cookie_and_401` (`security == [{"sessionCookie": []}]` and `"401"` in its responses; `components.securitySchemes.sessionCookie` is `apiKey` in `cookie` named `febio_session`)
- [X] T037 [P] [US2] Write `backend/tests/unit/test_cross_site_requests.py` against a minimal Starlette app wrapped in `CrossSiteRequestMiddleware`: `test_req_au_014_post_with_foreign_origin_is_refused_with_403_problem`, `test_req_au_014_post_with_sec_fetch_site_cross_site_is_refused`, `test_req_au_014_post_with_sec_fetch_site_same_site_is_refused` (only `same-origin` and `none` pass), `test_req_au_014_post_from_same_origin_passes` (`Origin` host and port equal to `Host`), `test_req_au_014_post_without_origin_and_fetch_metadata_passes` (curl and scripts), `test_req_au_014_get_is_never_refused`, `test_req_au_014_put_patch_delete_are_checked_like_post`
- [X] T038 [US2] Switch existing tests that call `/api/v1/jobs/...` to authenticated clients so that they keep testing spec 001 behaviour: use `authenticated_client` in `backend/tests/contract/test_dummy_flag.py` and `backend/tests/contract/test_error_shape.py`; use `signed_in_client` in `backend/tests/integration/test_job_lifecycle.py` and `backend/tests/integration/test_job_logging.py`; use `e2e_client` for all job calls in `backend/tests/e2e/test_stack_smoke.py`, `backend/tests/e2e/test_stack_resilience.py` and `backend/tests/e2e/test_stack_load.py` (health calls stay anonymous). Depends on T027, T029

### Implementation for User Story 2

- [X] T039 [US2] Implement `CrossSiteRequestMiddleware` (pure ASGI) in `backend/src/febio_platform/identity/internal/csrf.py`, following research R2. For `POST`, `PUT`, `PATCH` and `DELETE`, refuse with a 403 Problem (`title` "Forbidden", `detail` "Cross-site request refused.", `application/problem+json`) if `Sec-Fetch-Site` is present and not in `{"same-origin", "none"}`, or if `Origin` is present and its `host[:port]` differs from the `Host` header. Export it from `backend/src/febio_platform/identity/__init__.py` (REQ-AU-014)
- [X] T040 [US2] Wire protection into `backend/src/febio_platform/app/main.py`: `include_public(app, health.router)`; `include_protected(app, jobs.router)`; `include_protected(app, jobs.dummy_router)` when enabled; `app.add_middleware(CrossSiteRequestMiddleware)`; call `assert_all_routes_protected(app)` before `return app`. Update the FastAPI `description` to "Health, authentication, job submission and job status." (REQ-AU-010, REQ-AU-011)
- [X] T041 [US2] Regenerate `backend/openapi.json` (REQ-AU-013) and confirm that `backend/tests/contract/test_openapi_contract.py` (spec 001 design contract) still passes

**Checkpoint**: The API is closed. T036–T038 pass; health is unchanged; nobody can sign in yet except through test fixtures.

---

## Phase 4: User Story 1 — Sign in before using the platform (Priority: P1) 🎯 MVP

**Goal**: A user signs in with sign-in name and password. Failures are identical and
non-revealing. The frontend shows the sign-in screen for any page while signed out and
returns to the requested page.

**Independent Test**: With one account (`make_account`, or the CLI `create` from T028), open a
deep link while signed out → sign-in screen → sign in → the requested page. Wrong password,
unknown name and deactivated account show the same message.

### Backend tests for User Story 1 (write first, see them fail) ⚠️

- [X] T042 [P] [US1] Write `backend/tests/integration/test_sign_in.py`: `test_req_au_001_valid_sign_in_returns_session_and_cookie` (200, `SessionView` with `account.display_name`, `expires_at` ≈ now + 7 days, `idle_timeout_seconds` 28800, `Set-Cookie: febio_session=...; HttpOnly; Path=/api; SameSite=Strict`), `test_req_au_001_cookie_from_sign_in_opens_protected_endpoint`, `test_req_au_004_sign_in_name_with_other_case_and_spaces_works` (`" Anna@Example.COM "`), `test_req_au_005_every_sign_in_issues_a_new_secret` (two sign-ins → different secrets; an old cookie sent with the sign-in request is not reused), `test_req_au_002_unknown_wrong_and_deactivated_give_identical_401` (status, headers apart from date and request ID, and body apart from `request_id`/`instance` are identical; `title` "Sign-in failed", `detail` "The sign-in name or password is incorrect."), `test_req_au_001_sign_in_sets_last_sign_in_at`, `test_req_au_026_rehash_when_parameters_changed` (stored hash made with lower parameters is replaced after sign-in), `test_req_au_010_sign_in_request_with_missing_fields_returns_422_without_values` (no field message contains the submitted password)
- [X] T043 [P] [US1] Write `backend/tests/integration/test_sign_in_timing.py`: `test_req_au_003_unknown_and_wrong_password_take_similar_time` (50 attempts each for an unknown name, a wrong password and a deactivated account, with the rate limit raised high in the settings; medians differ by less than 20 %, SC-003)
- [X] T044 [P] [US1] Write `backend/tests/unit/test_sign_in_unavailable.py`: `test_req_au_006_database_error_during_sign_in_returns_503_problem` (patch the account lookup to raise `sqlalchemy.exc.OperationalError`; 503 with `detail` "The service is temporarily unavailable. Try again later.") and `test_req_au_006_unavailable_attempt_is_not_counted` (the failure-recording function is not called)
- [X] T045 [P] [US1] Write `backend/tests/contract/test_auth_openapi_contract.py`, loading `specs/004-user-auth/contracts/openapi.yaml` like `test_openapi_contract.py` does for spec 001: `test_req_au_013_sign_in_matches_design` (`POST /api/v1/auth/session` with `operationId` `signIn`, `security: []`, responses 200/401/403/422/429/503), `test_req_au_013_schemas_have_designed_properties` for `SignInRequest`, `AccountView` and `SessionView`, and `test_req_au_064_no_response_schema_has_password_or_secret_field`

### Backend implementation for User Story 1

- [X] T046 [US1] Add to `backend/src/febio_platform/identity/schemas.py`: `SignInRequest` (`model_config = ConfigDict(extra="forbid")`; `sign_in_name: str` with `min_length=1`, `max_length=254`; `password: SecretStr` with `min_length=1`, `max_length=1024`, JSON schema `format: password`, `writeOnly: true`), `AccountView` (`sign_in_name`, `display_name`) and `SessionView` (`account: AccountView`, `expires_at: datetime`, `idle_timeout_seconds: int`) (data-model.md, contracts/openapi.yaml)
- [X] T047 [US1] Implement `sign_in(db, sign_in_name, password, client_address, settings) -> tuple[secret, SessionView]` in `backend/src/febio_platform/identity/internal/sessions.py`, following plan.md "Sign-in". Normalise the name and look up the account. If it is unknown, call `verify_dummy(password)` and refuse. If it is deactivated or the password is wrong, verify the real hash and refuse. Every refusal raises one shared `SignInFailed` (internal). On success, create the session, set `last_sign_in_at = now()` and rehash when `needs_rehash`. Database errors propagate as `ServiceUnavailable` (internal) (REQ-AU-001 to REQ-AU-006). Leave a clearly marked hook where US5 adds the rate-limit check and failure recording (T084)
- [X] T048 [US1] Implement `public_router` in `backend/src/febio_platform/identity/router.py`: `@public_router.post("/api/v1/auth/session", operation_id="signIn", tags=["auth"], response_model=SessionView, responses=problem_responses(401, 403, 422, 429, 503), openapi_extra={"security": []})`, a `def` endpoint that takes the client address from `request.client.host`. Map `SignInFailed` to `ProblemError(401, "Sign-in failed", "The sign-in name or password is incorrect.")` and `ServiceUnavailable` to `ProblemError(503, "Service Unavailable", "The service is temporarily unavailable. Try again later.")`. On success, call `set_session_cookie(response, secret, max_age=<seconds until expires_at>, secure=settings.session_cookie_secure)`. Export `public_router` from `identity/__init__.py`
- [X] T049 [US1] In `backend/src/febio_platform/app/main.py`, call `include_public(app, identity.public_router)` and call `identity.init_password_hashing()` in the lifespan (and once in `create_app` so that tests without a lifespan work); then regenerate `backend/openapi.json`

### Frontend tests for User Story 1 (write first, see them fail) ⚠️

- [X] T050 [P] [US1] Write `frontend/src/app/core/auth/return-url.spec.ts`: `REQ-AU-031: accepts /projects/42?tab=a`, `REQ-AU-031: rejects //evil.example`, `REQ-AU-031: rejects /\\evil.example`, `REQ-AU-031: rejects https://evil.example and javascript:alert(1)`, `REQ-AU-031: rejects empty or missing and falls back to /`, `REQ-AU-031: rejects /sign-in itself and falls back to /`
- [X] T051 [P] [US1] Write `frontend/src/app/core/auth/auth.service.spec.ts` with `HttpTestingController`: `REQ-AU-015: loadSession sets account on 200`, `REQ-AU-030: loadSession sets account to null on 401`, `REQ-AU-030: loadSession calls the API only once while a call is running`, `REQ-AU-001: signIn posts sign_in_name and password and sets account`, `REQ-AU-036: signIn rejects with the HTTP status on 401, 403, 429 and 503`
- [X] T052 [P] [US1] Write `frontend/src/app/core/auth/auth.guard.spec.ts` and `frontend/src/app/core/auth/guest.guard.spec.ts`: `REQ-AU-030: signed-out user is redirected to /sign-in with returnUrl of the requested URL`, `REQ-AU-030: signed-in user passes`, `REQ-AU-030: other API errors let the route load`, `REQ-AU-035: signed-in user opening /sign-in is sent to /`, `REQ-AU-035: signed-out user may open /sign-in`
- [X] T053 [P] [US1] Write `frontend/src/app/core/auth/auth.interceptor.spec.ts`: `REQ-AU-032: 401 from a protected request clears the account and navigates to /sign-in with the current URL as returnUrl`, `REQ-AU-032: 401 from POST /api/v1/auth/session does not navigate`, `REQ-AU-032: other statuses pass through unchanged`, `REQ-AU-032: the request is not retried`
- [X] T054 [P] [US1] Write `frontend/src/app/pages/sign-in/sign-in.spec.ts`: `REQ-AU-036: shows "The sign-in name or password is incorrect." on 401`, `REQ-AU-036: shows "The service is temporarily unavailable. Try again later." on 503 and on network error`, `REQ-AU-036: shows "The request was blocked. Reload the page and try again." on 403`, `REQ-AU-036: the message is in an element with role="alert"`, `REQ-AU-036: clears the password but keeps the name after a failure`, `REQ-AU-031: navigates to the validated returnUrl after success`, `REQ-AU-036: fields have autocomplete username and current-password and a labelled show/hide toggle`, `REQ-AU-036: the button is disabled and a progress bar shows while signing in`
- [X] T055 [P] [US1] Make the existing frontend tests work behind the guard. Add to `frontend/e2e/helpers.ts` the helpers `stubSignedIn(page, account = { sign_in_name: 'anna@example.com', display_name: 'Anna Example' })` and `stubSignedOut(page)`, which answer `GET /api/v1/auth/session` through `page.route` with 200 or 401. Call `stubSignedIn` in `beforeEach` of `frontend/e2e/routing.spec.ts`, `frontend/e2e/theme.spec.ts` and `frontend/e2e/a11y-contrast.spec.ts`. Provide `provideHttpClient()` and `provideHttpClientTesting()` in `frontend/src/app/app.spec.ts`
- [X] T056 [P] [US1] Write `frontend/e2e/auth.spec.ts` (API stubbed with `page.route`): `REQ-AU-030: opening /some/deep/link signed out shows the sign-in screen`, `REQ-AU-031: after signing in the deep link is shown (here: the not-found view)`, `REQ-AU-031: returnUrl=//evil.example leads to the start page`, `REQ-AU-002: wrong credentials show the non-revealing message`, `REQ-AU-036: the sign-in screen has no axe violations in light and dark theme`, `REQ-AU-036: the theme toggle works on the sign-in screen`

### Frontend implementation for User Story 1

- [X] T057 [P] [US1] Implement `frontend/src/app/core/auth/return-url.ts`: `safeReturnUrl(value: string | null | undefined, router: Router): string`, following contracts/ui-screens.md "Return URL"
- [X] T058 [US1] Implement `frontend/src/app/core/auth/auth.service.ts` (`providedIn: 'root'`): signal `account: Signal<AccountView | null>`; `loadSession()`, which reuses one in-flight request; `signIn(signInName, password)`; and `clear()`. Use the ADR-009 `ApiClient` and types from `core/api/schema.d.ts`; never store anything in `localStorage` or `sessionStorage`
- [X] T059 [US1] Implement the guards and the interceptor: `authGuard: CanActivateFn` in `frontend/src/app/core/auth/auth.guard.ts`, `guestGuard: CanActivateFn` in `frontend/src/app/core/auth/guest.guard.ts` and `authInterceptor: HttpInterceptorFn` in `frontend/src/app/core/auth/auth.interceptor.ts`, as in contracts/ui-screens.md. Register the interceptor in `frontend/src/app/app.config.ts` with `provideHttpClient(withInterceptors([authInterceptor]))`
- [X] T060 [US1] Implement the sign-in page `frontend/src/app/pages/sign-in/sign-in.ts` (+ `.html`, `.scss`). Use a reactive form, `mat-form-field`, `matInput`, a password show/hide `mat-icon-button` with an `aria-label`, a `mat-flat-button` "Sign in", a `mat-progress-bar` while the request runs and a message area with `role="alert"` showing the texts from contracts/ui-screens.md; use design tokens only, no literal colours. In `frontend/src/app/app.routes.ts`, add `{ path: 'sign-in', title: 'Sign in · FEBio Web Platform', canActivate: [guestGuard], loadComponent: ... }` and put `canActivate: [authGuard]` on every other route, including `**`

**Checkpoint (MVP)**: US2 + US1 give a closed API and a working sign-in. Backend: T042–T045 pass. Frontend: `npm run check` and `npm run e2e` pass.

---

## Phase 5: User Story 3 — Stay signed in, sign out and change password (Priority: P1)

**Goal**: Sessions last across reloads and restarts until the 8-hour idle timeout or the 7-day
lifetime. The user sees who is signed in, can sign out (which ends the session on the server)
and can change their own password (which ends their other sessions).

**Independent Test**: Sign in, reload, restart the browser → still signed in. Sign out → a
replayed cookie is refused. Change the password in browser A → browser B is signed out, A is
not.

### Backend tests for User Story 3 (write first, see them fail) ⚠️

- [X] T061 [P] [US3] Write `backend/tests/integration/test_session_lifecycle.py`. `test_req_au_020_cookie_has_max_age_until_expires_at` and `test_req_au_020_same_cookie_works_across_many_requests` (10 requests, SC-006). `test_req_au_021_session_idle_longer_than_timeout_is_refused` and `test_req_au_022_session_past_expires_at_is_refused_even_if_active`: set `last_seen_at` or `expires_at` back in the database; expect 401 with the cookie cleared, and `ended_at`/`end_reason` set to `idle_timeout` or `max_lifetime`. `test_req_au_021_last_seen_at_is_written_at_most_once_per_60_seconds`. `test_req_au_023_sign_out_ends_only_this_session` (two sessions: after `DELETE`, the first is refused and the second still works; the response is 204 and clears the cookie). `test_req_au_023_ended_session_never_becomes_valid_again`. `test_req_au_015_get_session_returns_only_account_and_expiry`
- [X] T062 [P] [US3] Write `backend/tests/integration/test_change_password.py`: `test_req_au_028_change_password_keeps_current_and_ends_other_sessions` (204; the other session gets `end_reason` `password_changed`; the old password fails and the new one works), `test_req_au_029_wrong_current_password_returns_403_and_changes_nothing` (title "Current password incorrect"), `test_req_au_029_rule_violation_returns_422_on_new_password` (`errors[0].field == "new_password"`, message "The password must have at least 12 characters."), `test_req_au_029_new_password_equal_to_sign_in_name_is_rejected`
- [X] T063 [P] [US3] Extend `backend/tests/contract/test_auth_openapi_contract.py`: `test_req_au_013_get_session_sign_out_and_change_password_match_design` (`getSession`, `signOut`, `changePassword` with their responses and `security: [{sessionCookie: []}]`), and `ChangePasswordRequest` with designed properties

### Backend implementation for User Story 3

- [X] T064 [US3] Extend `find_valid_session` in `backend/src/febio_platform/identity/internal/sessions.py`, following research R7. If `now >= expires_at`, end the session with `max_lifetime`; if `now - last_seen_at > session_idle_timeout_seconds`, end it with `idle_timeout`; both return `None`. Otherwise set `last_seen_at = now` only if the stored value is more than 60 s old (REQ-AU-020 to REQ-AU-022)
- [X] T065 [US3] Add `change_password(db, current: CurrentAccount, current_password: SecretStr, new_password: SecretStr) -> int` to `backend/src/febio_platform/identity/internal/accounts.py`. It verifies the current password (raising `CurrentPasswordIncorrect`, internal), checks the rules against the account's sign-in name, stores the new hash and `password_changed_at`, and calls `end_all_sessions(..., reason="password_changed", except_session_id=current.session_id)`. Leave a marked hook for US5 to record a wrong current password as a failure (T084) (REQ-AU-028, REQ-AU-029)
- [X] T066 [US3] Add `ChangePasswordRequest` (`extra="forbid"`; `current_password` and `new_password`, each `SecretStr` with length 1–1024, `format: password`, `writeOnly`) to `backend/src/febio_platform/identity/schemas.py`. Implement `router` in `backend/src/febio_platform/identity/router.py`: `GET /api/v1/auth/session` (`getSession`, returns `SessionView`); `DELETE /api/v1/auth/session` (`signOut`, status 204, `end_session(..., "signed_out")`, clears the cookie); `POST /api/v1/auth/password` (`changePassword`, status 204; `CurrentPasswordIncorrect` → `ProblemError(403, "Current password incorrect", "The current password is incorrect.")`; `PasswordRuleViolation` → a 422 `ValidationProblem` with `errors=[{"field": "new_password", "message": <rule message>}]`; responses as in contracts/openapi.yaml). Export `router` and add `include_protected(app, identity.router)` in `backend/src/febio_platform/app/main.py`
- [X] T067 [US3] Regenerate `backend/openapi.json` (and, on Case B, `frontend/src/app/core/api/schema.d.ts` with `npm run api:generate`)

### Frontend tests for User Story 3 (write first, see them fail) ⚠️

- [X] T068 [P] [US3] Extend `frontend/src/app/core/auth/auth.service.spec.ts`: `REQ-AU-034: signOut calls DELETE and clears the account even when the call fails`, `REQ-AU-028: changePassword posts current_password and new_password`
- [X] T069 [P] [US3] Write `frontend/src/app/core/auth/account-menu/account-menu.spec.ts`: `REQ-AU-033: shows the display name as menu trigger`, `REQ-AU-033: the menu offers "Change password" and "Sign out"`, `REQ-AU-034: "Sign out" navigates to /sign-in`, `REQ-AU-033: nothing is shown while signed out`
- [X] T070 [P] [US3] Write `frontend/src/app/pages/change-password/change-password.spec.ts`: `REQ-AU-037: shows the success text on 204 and resets the form`, `REQ-AU-037: shows "The current password is incorrect." on 403`, `REQ-AU-037: shows the server rule message under the new password field on 422`, `REQ-AU-037: shows "The passwords do not match." without calling the API`, `REQ-AU-037: fields use autocomplete current-password and new-password`
- [X] T071 [P] [US3] Extend `frontend/e2e/auth.spec.ts`: `REQ-AU-020: reloading 10 times stays signed in`, `REQ-AU-033: the toolbar shows the display name`, `REQ-AU-034: signing out shows the sign-in screen`, `REQ-AU-032: a 401 during use leads to sign-in and back to the same page`, `REQ-AU-037: change password from the account menu`, `REQ-AU-036: the change-password screen has no axe violations in both themes`

### Frontend implementation for User Story 3

- [X] T072 [US3] Add `signOut()` and `changePassword(currentPassword, newPassword)` to `frontend/src/app/core/auth/auth.service.ts`
- [X] T073 [US3] Implement the `AccountMenu` component in `frontend/src/app/core/auth/account-menu/account-menu.ts` (`mat-menu` triggered by a `mat-button` with the display name and an account icon; items "Change password" → `/account/password` and "Sign out"), and place `<app-account-menu />` before `<app-theme-toggle />` in `frontend/src/app/app.html` (import in `frontend/src/app/app.ts`)
- [X] T074 [US3] Implement the change-password page `frontend/src/app/pages/change-password/change-password.ts` (+ `.html`, `.scss`): a reactive form with three password fields, a cross-field "passwords do not match" validator, messages from contracts/ui-screens.md in `role="alert"` or `mat-error`. Add the route `{ path: 'account/password', title: 'Change password · FEBio Web Platform', canActivate: [authGuard], loadComponent: ... }` to `frontend/src/app/app.routes.ts`

**Checkpoint**: All three P1 stories work. A user can sign in, stay signed in, sign out and change their password.

---

## Phase 6: User Story 4 — Administrator manages accounts without a UI (Priority: P2)

**Goal**: `create`, `set-password`, `deactivate`, `reactivate` and `list` commands; no
self-registration.

**Independent Test**: Run each command against the Compose stack (quickstart steps 1 and 5).
Deactivate and set-password end the account's sessions; list shows no password data.

### Tests for User Story 4 (write first, see them fail) ⚠️

- [X] T075 [P] [US4] Write `backend/tests/unit/test_accounts_cli.py` (argument parsing only, no database): `test_req_au_053_no_command_accepts_a_password_argument` (`--password` is rejected by every sub-command with exit 2), `test_req_au_053_without_terminal_and_without_password_stdin_exits_2`, `test_req_au_053_password_stdin_reads_exactly_one_line`, `test_req_au_053_prompt_mismatch_exits_1`, `test_req_au_050_all_five_sub_commands_exist`, `test_req_au_054_list_prints_columns_without_password_data` (fake records; header `SIGN-IN NAME  DISPLAY NAME  STATUS  CREATED  LAST SIGN-IN`; `never` for no sign-in)
- [X] T076 [P] [US4] Write `backend/tests/integration/test_account_commands.py`, calling `main(argv)` of `febio_platform.app.accounts` with `capsys` and stdin: `test_req_au_051_create_then_sign_in_works`, `test_req_au_051_duplicate_name_in_other_case_exits_1_and_changes_nothing`, `test_req_au_052_create_with_short_password_exits_1_naming_the_rule`, `test_req_au_024_deactivate_ends_all_sessions_and_reports_count` ("2 sessions ended."; both cookies refused; sign-in refused with the generic 401), `test_req_au_024_set_password_ends_all_sessions_and_only_new_password_works`, `test_req_au_050_reactivate_allows_sign_in_again_old_sessions_stay_ended`, `test_req_au_054_list_shows_status_and_last_sign_in`, `test_req_au_050_unknown_account_exits_1`, `test_req_au_053_password_never_appears_in_output` (stdout + stderr)
- [X] T077 [P] [US4] Write `backend/tests/contract/test_no_self_registration.py`: `test_req_au_055_no_operation_creates_accounts` (the generated OpenAPI operation IDs are exactly the spec 001 operations plus `signIn`, `getSession`, `signOut` and `changePassword`)

### Implementation for User Story 4

- [X] T078 [US4] Add to `backend/src/febio_platform/identity/internal/accounts.py`: `set_password(sign_in_name, password) -> int` (rules, new hash, `password_changed_at`, `end_all_sessions(..., "password_set")`), `deactivate_account(sign_in_name) -> int` (`is_active = false` and `end_all_sessions(..., "account_deactivated")` in one transaction), `reactivate_account(sign_in_name) -> None` and `list_accounts() -> list[AccountRecord]` ordered by sign-in name; unknown names raise `AccountNotFound`. Export them from `backend/src/febio_platform/identity/__init__.py` (REQ-AU-024, REQ-AU-050, REQ-AU-054)
- [X] T079 [US4] Add the sub-commands `set-password`, `deactivate`, `reactivate` and `list` to `backend/src/febio_platform/app/accounts.py`. Use the output texts from contracts/account-cli.md ("Account <name> deactivated; N sessions ended."), the fixed-width `list` table and exit codes 0/1/2/3. Make the module's `main(argv: list[str] | None = None) -> int` testable
- [X] T080 [P] [US4] Add a "Create the first account" section to `README.md` with the `docker compose exec api python -m febio_platform.app.accounts create ...` example, the non-interactive `--password-stdin` variant and a pointer to `specs/004-user-auth/contracts/account-cli.md` (REQ-AU-072)

**Checkpoint**: Accounts can be managed entirely from the command line; quickstart steps 1 and 5 work.

---

## Phase 7: User Story 5 — Repeated failed sign-ins are slowed down (Priority: P2)

**Goal**: 5 failures per sign-in name or 20 per client address in 15 minutes lead to `429`
with `Retry-After`, identically for unknown names, across all API processes.

**Independent Test**: Quickstart step 4: six wrong attempts for an existing and for an unknown
name; the sixth answers `429`; the correct password works after the window.

### Backend tests for User Story 5 (write first, see them fail) ⚠️

- [X] T081 [P] [US5] Write `backend/tests/integration/test_rate_limit.py`: `test_req_au_040_sixth_attempt_after_5_failures_is_refused_with_429_and_retry_after` (`detail` "Too many failed sign-in attempts. Try again later."; `Retry-After` ≥ 1), `test_req_au_040_password_is_not_checked_while_limited` (spy on `verify_password` and `verify_dummy`: not called), `test_req_au_040_correct_password_works_after_window` (move `attempted_at` back), `test_req_au_040_refused_attempts_are_not_counted`, `test_req_au_042_unknown_name_is_limited_identically` (same statuses, bodies and headers), `test_req_au_041_20_failures_from_one_address_refuse_any_name`, `test_req_au_044_limits_are_shared_between_two_app_instances` (two `create_app` instances, one database), `test_req_au_029_wrong_current_password_counts_towards_the_limit` (4 failed sign-ins + 1 wrong current password → next sign-in 429), `test_req_au_040_old_failures_are_deleted_on_insert`, `test_req_au_040_name_key_is_a_hash_not_the_name` (no stored row contains the name bytes)
- [X] T082 [P] [US5] Write `backend/tests/unit/test_retry_after.py`: `test_req_au_040_retry_after_is_seconds_until_oldest_counted_failure_leaves_window` (rounded up, at least 1), `test_req_au_043_limits_come_from_settings`

### Backend implementation for User Story 5

- [X] T083 [US5] Implement `backend/src/febio_platform/identity/internal/rate_limit.py`: `name_key(normalised_name) -> bytes` (SHA-256); `check_limits(db, name_key, client_address, settings) -> None`, which counts failures in the window per name key and per address and raises `RateLimited(retry_after_seconds, limit="name" | "address")` (internal) when the count is ≥ the limit; `record_failure(db, name_key, client_address, settings) -> None` (inserts a row and deletes rows older than the window) (research R5, REQ-AU-040 to REQ-AU-044)
- [X] T084 [US5] Wire rate limiting in. In `sign_in` (`backend/src/febio_platform/identity/internal/sessions.py`), call `check_limits` before any lookup or verification and `record_failure` on every `SignInFailed` (not on `ServiceUnavailable`). In `change_password` (`backend/src/febio_platform/identity/internal/accounts.py`), call `check_limits` with the account's name key first and `record_failure` on `CurrentPasswordIncorrect`. In `backend/src/febio_platform/identity/router.py`, map `RateLimited` to `ProblemError(429, "Too Many Requests", "Too many failed sign-in attempts. Try again later.", headers={"Retry-After": str(seconds)})` for both endpoints. Regenerate `backend/openapi.json`

### Frontend tests and implementation for User Story 5

- [X] T085 [P] [US5] Extend `frontend/src/app/pages/sign-in/sign-in.spec.ts` and `frontend/src/app/pages/change-password/change-password.spec.ts`: `REQ-AU-036: shows "Too many failed attempts. Try again in N minutes." on 429, with N from Retry-After rounded up` and `REQ-AU-036: falls back to "Try again later." without Retry-After`
- [X] T086 [US5] Implement the 429 message in `frontend/src/app/pages/sign-in/sign-in.ts` and `frontend/src/app/pages/change-password/change-password.ts`, in a shared helper `frontend/src/app/core/auth/retry-after-message.ts` (+ `.spec.ts`)

**Checkpoint**: Password guessing is slowed down; all P1 and P2 stories work.

---

## Phase 8: User Story 6 — Security events are traceable (Priority: P3)

**Goal**: One structured log entry per sign-in attempt, session end, password change attempt,
account command and refused cross-site request, without secrets.

**Independent Test**: Perform every event type, capture logs, check fields; search all captured
output for the test passwords and session secrets: zero hits (SC-007).

### Tests for User Story 6 (write first, see them fail) ⚠️

- [X] T087 [P] [US6] Write `backend/tests/integration/test_auth_logging.py` with `log_capture`. `test_req_au_060_successful_sign_in_logs_one_sign_in_attempt_succeeded` checks the fields `outcome`, `account_id`, `account_known=True`, `client_address`, `session_id` and `request_id`. `test_req_au_060_failed_and_rate_limited_and_unavailable_attempts_are_logged_with_outcome` checks that rate-limited entries carry `limit`. `test_req_au_061_unknown_name_is_logged_as_unknown_without_the_name`. `test_req_au_062_each_session_end_reason_logs_one_session_ended` is parametrised over all six reasons. `test_req_au_063_account_commands_log_account_command_with_action_and_outcome` checks `service="cli"`. `test_req_au_065_password_change_attempts_are_logged_with_outcome`. `test_req_au_014_refused_cross_site_request_is_logged`
- [X] T088 [P] [US6] Write `backend/tests/integration/test_secret_redaction.py`: `test_req_au_064_full_flow_logs_contain_no_password_hash_or_secret` (create account via CLI, sign in, wrong password, change password, sign out, deactivate; capture structlog entries and stdout; search for every test password, every issued session secret and the `$argon2id$` prefix: 0 hits, SC-007), `test_req_au_064_error_responses_never_echo_submitted_passwords` (422 and 401 bodies), `test_req_au_064_openapi_description_contains_no_example_passwords`

### Implementation for User Story 6

- [X] T089 [US6] Add the log events from `specs/004-user-auth/contracts/configuration-and-logs.md`, each with `structlog.get_logger(__name__)`: `sign_in_attempt` in `backend/src/febio_platform/identity/internal/sessions.py` (and in the router for `service_unavailable` and `rate_limited`); `session_ended` in `end_session`/`end_all_sessions` and the idle/lifetime branches (one entry per ended session; use `RETURNING id` to get the IDs); `password_change_attempt` in `backend/src/febio_platform/identity/internal/accounts.py`; `account_command` in `backend/src/febio_platform/app/accounts.py` (which calls `configure_logging(settings, "cli")` at start); `cross_site_request_refused` in `backend/src/febio_platform/identity/internal/csrf.py`
- [X] T090 [P] [US6] Copy the "New log events" table and the "Never logged" paragraph from `specs/004-user-auth/contracts/configuration-and-logs.md` into `specs/001-backend-foundation/contracts/configuration-and-logs.md`, and add `cli` to the list of `service` values

**Checkpoint**: All six stories are complete.

---

## Phase 9: Polish & Cross-Cutting Concerns

- [ ] T091 [P] Amend `specs/001-backend-foundation/spec.md`. In Clarifications, add "Amendment 2026-12-xx (spec 004): every endpoint except health and the API description now requires sign-in (REQ-AU-010)", and replace the assumption "No authentication: all endpoints are open…" with a pointer to spec 004 (Principle I: a behaviour change updates the spec in the same PR)
- [ ] T092 [P] Update `AGENTS.md`. Add `identity/` to the repository layout ("accounts, sessions, sign-in; its own layer below the feature modules"). Under "Module rules", add: "Add routers only with `identity.include_protected` or `identity.include_public`; only `getHealth` and `signIn` are public; `create_app` fails otherwise." Under "Backend rules", add: "Get the signed-in account with `Depends(identity.current_account)`." Under "Commands", add the account `create` command. Update the layers line to `app` → feature modules → `identity` → `core`
- [ ] T093 [P] Add ADR-010 and ADR-011 to the "Decisions" line of `AGENTS.md` (and ADR-007 to ADR-009 once spec 003 is merged)
- [ ] T094 Regenerate `backend/openapi.json` once more and, on Case B, `frontend/src/app/core/api/schema.d.ts`; confirm that the CI drift checks (`git diff --exit-code`) are clean
- [ ] T095 Run all backend gates in `backend/`: `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy`, `uv run lint-imports`, `uv run pytest --cov` (≥ 70 %), `uv run pytest -m integration`, `uv run alembic upgrade head && uv run alembic check`. Then `docker compose up -d --build` and `uv run pytest -m e2e` (REQ-AU-080)
- [ ] T096 Run all frontend gates in `frontend/`: `npm run check` (lint, styles, format, types, `api:check` on Case B, unit tests ≥ 70 %) and `npm run e2e` (REQ-AU-080)
- [ ] T097 Walk through every step of `specs/004-user-auth/quickstart.md` on a fresh stack, and have a second team member do steps 1–3 and 8 using only the README (SC-001, SC-006, SC-009). Record the outcome in the pull request
- [ ] T098 Open the pull request from `004-user-auth`. List REQ-AU-001 … REQ-AU-080 with their tests, state the ADR-009 case (T001), mention the migration revision `0002` and the spec 001 amendment, and ask the spec 003 owner to review because of the shared files (`app/main.py`, `compose.yaml`, Alembic revisions)

---

## Dependencies & Execution Order

### Phase dependencies

```text
Phase 1 Setup ──▶ Phase 2 Foundational ──▶ Phase 3 US2 ──▶ Phase 4 US1 (MVP) ──▶ Phase 5 US3
                                                             │
                                                             ├──▶ Phase 6 US4 (needs only Phase 2 + US1 for its tests)
                                                             ├──▶ Phase 7 US5 (needs US1 sign_in and US3 change_password)
                                                             └──▶ Phase 8 US6 (needs the code paths it logs: US1–US5)
                                                                                   ──▶ Phase 9 Polish
```

- **US2 before US1**: protection is switched on before sign-in exists. Tests use the fixtures
  from T027/T029, so nothing is blocked (plan, Implementation Order).
- **US4** can run in parallel with US3 once US1 is done (different files except
  `identity/internal/accounts.py`, which US3 T065 and US4 T078 both extend: do these two
  one after the other).
- **US5** extends `sign_in` (US1) and `change_password` (US3).
- **US6** adds logging to every path, so it comes last.

### Within each story

1. Backend tests → see them fail
2. Backend implementation → backend tests pass → regenerate `openapi.json`
3. Frontend tests → see them fail
4. Frontend implementation → frontend tests pass

### Parallel opportunities

- Phase 1: T004–T008 together (different files) after T002/T003 (both edit `pyproject.toml`).
- Phase 2: the test tasks T009–T013 together; then T015, T016, T018, T019, T020, T021 together; frontend groundwork T030–T033 in parallel with all backend foundation work.
- In every story, all test tasks marked [P] together; **frontend tests and frontend
  implementation can run in parallel with backend implementation** once the story's API shape
  is fixed by `contracts/openapi.yaml`. Only the final `schema.d.ts` regeneration waits for the
  backend.

### Parallel example: User Story 1

```text
# Backend tests together:
T042 test_sign_in.py · T043 test_sign_in_timing.py · T044 test_sign_in_unavailable.py · T045 test_auth_openapi_contract.py
# Frontend tests together (can start alongside T046–T049):
T050 return-url.spec · T051 auth.service.spec · T052 guards · T053 interceptor · T054 sign-in.spec · T055 existing e2e · T056 auth e2e
```

### Parallel example: User Story 3

```text
T061 test_session_lifecycle.py · T062 test_change_password.py · T063 contract
T068 auth.service.spec · T069 account-menu.spec · T070 change-password.spec · T071 auth e2e
```

## Implementation Strategy

### MVP first (Setup → Foundational → US2 → US1)

1. Phases 1 and 2, then **US2** (API closed) and **US1** (sign-in), then stop and validate:
   quickstart steps 1–3 and 8.1–8.2. This is the smallest version that may be shown beyond
   the team's laptops.
2. **US3** completes the P1 scope (sessions, sign-out, change password).

### Incremental delivery

3. **US4**: the administrator commands, needed before real users are invited.
4. **US5**: rate limiting, needed before the platform is reachable over a network.
5. **US6**: security logging.
6. **Polish**: spec 001 amendment, AGENTS.md, gates, quickstart with a second team member.

Each checkpoint leaves both CIs green, so the work can be split across several pull requests
if the team prefers. Each PR names the REQ-IDs it covers.

## Notes

- [P] = different files, no dependency on an unfinished task.
- Commit after each task or logical group, naming the REQ-IDs.
- Every test must be seen failing before its implementation task starts.
- If the ADR-009 case changes during implementation (spec 003 merges in the meantime), rebase,
  delete the Case B files that duplicate spec 003's and keep spec 003's versions.
