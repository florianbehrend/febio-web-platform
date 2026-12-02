"""HTTP endpoints of the identity module (specs/004-user-auth/contracts/openapi.yaml).

``public_router`` holds sign-in, the only public identity operation (REQ-AU-012); include it
with ``include_public``.
"""

import math

from fastapi import APIRouter, Request, Response
from sqlalchemy.exc import OperationalError

from febio_platform.core.config import Settings
from febio_platform.core.db import session_scope
from febio_platform.core.errors import ProblemError, problem_responses
from febio_platform.identity.internal.errors import ServiceUnavailable, SignInFailed
from febio_platform.identity.internal.sessions import sign_in, utc_now
from febio_platform.identity.internal.tokens import set_session_cookie
from febio_platform.identity.schemas import SessionView, SignInRequest

public_router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def service_unavailable() -> ProblemError:
    return ProblemError(
        503, "Service Unavailable", "The service is temporarily unavailable. Try again later."
    )


@public_router.post(
    "/session",
    operation_id="signIn",
    summary="Sign in and start a session",
    description=(
        "Public. On success, sets the `febio_session` cookie (HttpOnly, SameSite=Strict, "
        "Path=/api, Secure unless SESSION_COOKIE_SECURE=false) and returns the session. "
        "Unknown sign-in name, wrong password and deactivated account all return the identical "
        "401 response (REQ-AU-002, REQ-AU-003). Cross-site requests are refused with 403 "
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
    client_address = request.client.host if request.client else "unknown"
    try:
        with session_scope() as db:
            secret, view = sign_in(db, body.sign_in_name, body.password, client_address, settings)
    except SignInFailed:
        raise ProblemError(
            401, "Sign-in failed", "The sign-in name or password is incorrect."
        ) from None
    except (ServiceUnavailable, OperationalError):
        raise service_unavailable() from None
    max_age = max(1, math.ceil((view.expires_at - utc_now()).total_seconds()))
    set_session_cookie(response, secret, max_age=max_age, secure=settings.session_cookie_secure)
    return view
