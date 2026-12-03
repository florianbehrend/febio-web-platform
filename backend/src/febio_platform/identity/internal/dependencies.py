"""The session dependency for protected routes (research R6/R7, REQ-AU-010, REQ-AU-013)."""

from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import APIKeyCookie

from febio_platform.core.config import Settings
from febio_platform.core.db import session_scope
from febio_platform.core.errors import ProblemError
from febio_platform.identity.internal.sessions import find_valid_session
from febio_platform.identity.internal.tokens import COOKIE_NAME, clear_cookie_header
from febio_platform.identity.schemas import CurrentAccount

#: Declared through APIKeyCookie so that every protected operation documents
#: ``security: [{sessionCookie: []}]`` in the OpenAPI description (REQ-AU-013).
cookie_scheme = APIKeyCookie(
    name=COOKIE_NAME,
    auto_error=False,
    scheme_name="sessionCookie",
    description=(
        "Opaque session secret set by signIn. HttpOnly, so it is not readable by scripts "
        "(REQ-AU-025)."
    ),
)


def not_authenticated(settings: Settings) -> ProblemError:
    """The 401 problem for a missing or ended session; it also clears the cookie."""
    return ProblemError(
        401,
        "Not authenticated",
        "Sign in to use this endpoint.",
        headers={"Set-Cookie": clear_cookie_header(settings.session_cookie_secure)},
    )


def require_session(
    request: Request, secret: Annotated[str | None, Depends(cookie_scheme)]
) -> CurrentAccount:
    """Validate the session cookie and store the account on ``request.state.account``."""
    settings: Settings = request.app.state.settings
    account = None
    if secret:
        with session_scope() as db:
            account = find_valid_session(db, secret, settings)
    if account is None:
        raise not_authenticated(settings)
    request.state.account = account
    return account


def current_account(request: Request) -> CurrentAccount:
    """The signed-in account of a protected request (set by :func:`require_session`)."""
    account = getattr(request.state, "account", None)
    if not isinstance(account, CurrentAccount):
        raise RuntimeError("current_account is only available on protected routes")
    return account
