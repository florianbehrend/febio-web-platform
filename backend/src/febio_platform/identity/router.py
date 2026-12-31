"""HTTP endpoints of the identity module (specs/004-user-auth/contracts/openapi.yaml).

``public_router`` holds sign-in, the only public identity operation (REQ-AU-012); include it
with ``include_public``. ``router`` holds the session and password operations and
``accounts_router`` the list of accounts to choose from (spec 011); include both with
``include_protected``.
"""

import math
from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.exc import OperationalError

from febio_platform.core.config import Settings
from febio_platform.core.db import session_scope
from febio_platform.core.errors import FieldError, ProblemError, problem_responses
from febio_platform.identity.internal.accounts import active_accounts, change_password
from febio_platform.identity.internal.dependencies import require_session
from febio_platform.identity.internal.errors import (
    CurrentPasswordIncorrect,
    PasswordRuleViolation,
    SamePassword,
    ServiceUnavailable,
    SignInFailed,
)
from febio_platform.identity.internal.rate_limit import RateLimited
from febio_platform.identity.internal.sessions import end_session, session_view, sign_in, utc_now
from febio_platform.identity.internal.tokens import clear_session_cookie, set_session_cookie
from febio_platform.identity.schemas import (
    AccountOption,
    ChangePasswordRequest,
    CurrentAccount,
    SessionView,
    SignInRequest,
)

log = structlog.get_logger(__name__)

public_router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
accounts_router = APIRouter(prefix="/api/v1/accounts", tags=["accounts"])

#: The same dependency that include_protected adds; FastAPI runs it once per request.
SignedIn = Annotated[CurrentAccount, Depends(require_session)]


def service_unavailable() -> ProblemError:
    return ProblemError(
        503, "Service Unavailable", "The service is temporarily unavailable. Try again later."
    )


def too_many_attempts(exc: RateLimited) -> ProblemError:
    """The same 429 whether the name or the address is limited (REQ-AU-040..042)."""
    return ProblemError(
        429,
        "Too Many Requests",
        "Too many failed sign-in attempts. Try again later.",
        headers={"Retry-After": str(exc.retry_after_seconds)},
    )


def _client_address(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@public_router.post(
    "/session",
    operation_id="signIn",
    summary="Sign in and start a session",
    description=(
        "Public. On success, sets the `febio_session` cookie (HttpOnly, SameSite=Strict, "
        "Path=/api, Secure unless SESSION_COOKIE_SECURE=false) and returns the session. "
        "Unknown sign-in name, wrong password and deactivated account all return the identical "
        "401 response (REQ-AU-002, REQ-AU-003), and so does a temporary password that was "
        "not replaced in time (REQ-AD-023). Cross-site requests are refused with 403 "
        "(REQ-AU-014)."
    ),
    response_model=SessionView,
    responses={
        200: {
            "description": "Signed in. A new session secret is set in the cookie (REQ-AU-005).",
            "headers": {
                "Set-Cookie": {
                    "description": (
                        "`febio_session=<secret>; HttpOnly; SameSite=Strict; Path=/api; "
                        "Max-Age=<seconds>` (+ `Secure`)"
                    ),
                    "schema": {"type": "string"},
                }
            },
        },
        **problem_responses(401, 403, 422, 429, 503),
    },
    openapi_extra={"security": []},
)
def sign_in_endpoint(body: SignInRequest, request: Request, response: Response) -> SessionView:
    settings: Settings = request.app.state.settings
    client_address = _client_address(request)
    try:
        with session_scope() as db:
            secret, view = sign_in(db, body.sign_in_name, body.password, client_address, settings)
    except RateLimited as exc:
        raise too_many_attempts(exc) from None
    except SignInFailed:
        raise ProblemError(
            401, "Sign-in failed", "The sign-in name or password is incorrect."
        ) from None
    except (ServiceUnavailable, OperationalError):
        # Whether the account exists is unknown here, so account_known is null.
        log.warning(
            "sign_in_attempt",
            outcome="service_unavailable",
            account_id=None,
            account_known=None,
            client_address=client_address,
        )
        raise service_unavailable() from None
    max_age = max(1, math.ceil((view.expires_at - utc_now()).total_seconds()))
    set_session_cookie(response, secret, max_age=max_age, secure=settings.session_cookie_secure)
    return view


@router.get(
    "/session",
    operation_id="getSession",
    summary="Return the signed-in account and session expiry",
    description=(
        "Used by the frontend to find out whether the user is signed in (REQ-AU-015), whether "
        "they are an administrator and whether they must change their password (REQ-AD-008)."
    ),
    response_model=SessionView,
    responses={200: {"description": "The session is valid."}},
)
def get_session(request: Request, account: SignedIn) -> SessionView:
    with session_scope() as db:
        return session_view(db, account, request.app.state.settings)


@router.delete(
    "/session",
    operation_id="signOut",
    summary="Sign out (end this session)",
    description=(
        "Ends the current session on the server and clears the cookie. Other sessions of the "
        "account stay valid (REQ-AU-023)."
    ),
    status_code=204,
    responses={
        204: {"description": "Signed out. The cookie is cleared (`Max-Age=0`)."},
        **problem_responses(403),
    },
)
def sign_out(request: Request, account: SignedIn) -> Response:
    settings: Settings = request.app.state.settings
    with session_scope() as db:
        end_session(db, account.session_id, "signed_out")
    response = Response(status_code=204)
    clear_session_cookie(response, secure=settings.session_cookie_secure)
    return response


@router.post(
    "/password",
    operation_id="changePassword",
    summary="Change the signed-in user's password",
    description=(
        "Replaces the password, ends all other sessions of the account and keeps the current "
        "one (REQ-AU-028). A wrong current password changes nothing and returns 403, not 401, "
        "so the frontend does not treat it as an ended session (REQ-AU-029). For an account "
        'whose password was set by an administrator, the change removes "must change '
        'password", and the new password must differ from the temporary one (REQ-AD-022).'
    ),
    status_code=204,
    responses={204: {"description": "Password changed."}, **problem_responses(403, 422, 429)},
)
def change_password_endpoint(
    body: ChangePasswordRequest, request: Request, account: SignedIn
) -> Response:
    settings: Settings = request.app.state.settings
    try:
        with session_scope() as db:
            change_password(
                db,
                account,
                body.current_password,
                body.new_password,
                _client_address(request),
                settings,
            )
    except RateLimited as exc:
        raise too_many_attempts(exc) from None
    except CurrentPasswordIncorrect:
        raise ProblemError(
            403, "Current password incorrect", "The current password is incorrect."
        ) from None
    except PasswordRuleViolation as exc:
        raise ProblemError(
            422,
            "Unprocessable Content",
            "The request contains invalid fields.",
            errors=[FieldError(field="new_password", message=exc.message)],
        ) from None
    except SamePassword as exc:
        raise ProblemError(
            422,
            "Unprocessable Content",
            "The request contains invalid fields.",
            errors=[FieldError(field="new_password", message=exc.message)],
        ) from None
    return Response(status_code=204)


@accounts_router.get(
    "",
    operation_id="listAccounts",
    summary="List the active accounts by display name, to choose group members (REQ-GR-011)",
    description="Identifiers are opaque. Sign-in names are never returned (REQ-GR-110).",
    response_model=list[AccountOption],
)
def list_accounts() -> list[AccountOption]:
    return active_accounts()
