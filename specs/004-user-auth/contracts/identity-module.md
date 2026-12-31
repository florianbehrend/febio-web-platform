# Contract: `identity` Module Public Interface

**Requirements**: REQ-AU-001 to REQ-AU-029, REQ-AU-040 to REQ-AU-055 | **Research**: R1–R9

`febio_platform.identity` owns accounts, sessions and sign-in failures. Other modules and the
composition root use only the names below, imported from `febio_platform.identity`. Everything
else is in `identity/internal/` and protected by an import-linter `forbidden` contract
(ADR-006). Layer: below the feature modules and above `core` (research R9).

## For the composition root (`app`)

| Name | Kind | Purpose |
|---|---|---|
| `router` | `APIRouter` | `GET` and `DELETE /api/v1/auth/session`, `POST /api/v1/auth/password`. Include with `include_protected` |
| `public_router` | `APIRouter` | `POST /api/v1/auth/session` (sign-in). Include with `include_public` |
| `require_session` | FastAPI dependency (sync `def`) | Validates the `febio_session` cookie (research R7), sets `request.state.account: CurrentAccount`, raises `ProblemError(401, "Not authenticated", ...)` and clears the cookie otherwise |
| `include_protected(app, router)` | function | `app.include_router(router, dependencies=[Depends(require_session)], responses=problem_responses(401))` |
| `include_public(app, router)` | function | `app.include_router(router)`; only for routers whose operations are in `PUBLIC_OPERATION_IDS` |
| `PUBLIC_OPERATION_IDS` | `frozenset[str]` | `{"getHealth", "signIn"}` (REQ-AU-012) |
| `assert_all_routes_protected(app)` | function | Raises `RuntimeError` naming each `APIRoute` that has neither `require_session` nor a public operation ID. Called at the end of `create_app` (research R6) |
| `SessionBeforeBodyMiddleware` | pure ASGI middleware | For the given `(method, path pattern)` routes, validates the session cookie before the request body is read; without a valid session, or with one of an account that must change its password (spec 013, REQ-AD-021), the application gets an empty body and answers the usual 401 or 403. Used for the geometry upload of spec 003, whose body can be 50 MB (REQ-AU-010). Added in `create_app` |
| `CrossSiteRequestMiddleware` | pure ASGI middleware | Refuses unsafe cross-site requests with a 403 problem (research R2). Added in `create_app` |
| `init_password_hashing()` | function | Computes the dummy hash used for timing equality (research R4); called once in the app lifespan |

## For the account commands (`app/accounts.py`)

All functions are synchronous, open their own `session_scope()`, log one `account_command`
entry (REQ-AU-063) and raise the errors below.

| Function | Result | Raises |
|---|---|---|
| `create_account(sign_in_name: str, display_name: str, password: SecretStr) -> AccountRecord` | the new account | `DuplicateSignInName`, `PasswordRuleViolation`, `InvalidAccountField` |
| `set_password(sign_in_name: str, password: SecretStr) -> int` | number of sessions ended | `AccountNotFound`, `PasswordRuleViolation` |
| `deactivate_account(sign_in_name: str) -> int` | number of sessions ended | `AccountNotFound` |
| `reactivate_account(sign_in_name: str) -> None` | — | `AccountNotFound` |
| `list_accounts() -> list[AccountRecord]` | all accounts, ordered by sign-in name | — |

## For later feature modules

| Name | Kind | Purpose |
|---|---|---|
| `current_account(request: Request) -> CurrentAccount` | FastAPI dependency | The signed-in account of a protected request. Used by the ownership feature (spec 006) |
| `display_names(account_ids: Collection[UUID]) -> dict[UUID, str]` | function | Display names of the given accounts, active or not; unknown IDs are absent; one query. Shows an item's owner (spec 006, REQ-OW-013) |
| `find_account(sign_in_name: str) -> AccountRef` | function | The account with this sign-in name, normalised as for sign-in; raises `AccountNotFound`. For the ownership transfer command (spec 006, REQ-OW-042). Logs nothing |
| `account_is_active(*, session: Session, account_id: UUID) -> bool` | function | Whether the account exists and is active, read with a shared row lock in the caller's transaction, so it is not deactivated before the caller commits. For the ownership transfer command (spec 006, REQ-OW-042). Logs nothing |

## Schemas (`identity/schemas.py`)

`SignInRequest`, `ChangePasswordRequest`, `AccountView`, `SessionView` (API, see
[openapi.yaml](openapi.yaml)); `CurrentAccount`, `AccountRecord`, `AccountRef` (spec 006: `account_id`, `is_active`) (internal views, see
[data-model.md](../data-model.md)).

## Errors (exported from `identity`)

| Error | Meaning | Maps to |
|---|---|---|
| `DuplicateSignInName` | sign-in name already used (after normalisation) | CLI exit 1 |
| `AccountNotFound` | no account with that sign-in name | CLI exit 1 |
| `PasswordRuleViolation(rule_id, message)` | a password rule is broken (data-model.md) | CLI exit 1; HTTP 422 on change password |
| `InvalidAccountField(field, message)` | sign-in name or display name breaks a rule | CLI exit 1 |

## Guarantees

- No function returns or logs a password, hash or session secret (REQ-AU-064).
- Every session-ending path uses one conditional update and logs exactly one
  `session_ended` entry per session ended (data-model.md).
- Endpoints are `def`, not `async def`, and use `session_scope()` (AGENTS.md).
