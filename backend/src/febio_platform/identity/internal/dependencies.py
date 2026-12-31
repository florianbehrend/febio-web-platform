"""The session dependency for protected routes (research R6/R7, REQ-AU-010, REQ-AU-013).

Spec 013 adds two refusals: an account that must change its password reaches only the
operations of :data:`PASSWORD_CHANGE_OPERATION_IDS` (REQ-AD-021), and
:func:`require_administrator` guards the operations under ``/admin`` (REQ-AD-007).
"""

from typing import Annotated

import structlog
from fastapi import Depends, Request
from fastapi.security import APIKeyCookie

from febio_platform.core.config import Settings
from febio_platform.core.db import session_scope
from febio_platform.core.errors import ProblemError
from febio_platform.identity.internal.sessions import find_valid_session
from febio_platform.identity.internal.tokens import COOKIE_NAME, clear_cookie_header
from febio_platform.identity.schemas import CurrentAccount

log = structlog.get_logger(__name__)

#: The only operations an account that must change its password may call (REQ-AD-021).
PASSWORD_CHANGE_OPERATION_IDS = frozenset({"getSession", "changePassword", "signOut"})

#: The extension member `code` of the refusal; a reason code, not a password.
REFUSAL_CODE = "password_change_required"
NOT_ADMINISTRATOR = "not_administrator"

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


class PasswordChangeRequired(ProblemError):
    """The account must choose its own password before anything else (REQ-AD-021).

    A 403, not a 401: the session stays valid. Clients tell it from other refusals by the
    extension member ``code``.
    """

    def __init__(self) -> None:
        super().__init__(
            403,
            "Password change required",
            "Your password was set by an administrator. Change it to continue.",
            code=REFUSAL_CODE,
        )


def _operation_id(request: Request) -> str | None:
    """The operation id of the matched route; ``None`` where the route has none."""
    operation_id = getattr(request.scope.get("route"), "operation_id", None)
    return operation_id if isinstance(operation_id, str) else None


def _log_refused(account: CurrentAccount, operation_id: str | None, reason: str) -> None:
    """One ``administration_refused`` entry, without any name (REQ-AD-067)."""
    log.warning(
        "administration_refused",
        account_id=str(account.account_id),
        operation_id=operation_id,
        reason=reason,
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
    if account.must_change_password:
        operation_id = _operation_id(request)
        if operation_id not in PASSWORD_CHANGE_OPERATION_IDS:
            _log_refused(account, operation_id, REFUSAL_CODE)
            raise PasswordChangeRequired
    request.state.account = account
    return account


def current_account(request: Request) -> CurrentAccount:
    """The signed-in account of a protected request (set by :func:`require_session`)."""
    account = getattr(request.state, "account", None)
    if not isinstance(account, CurrentAccount):
        raise RuntimeError("current_account is only available on protected routes")
    return account


def require_administrator(
    request: Request, account: Annotated[CurrentAccount, Depends(current_account)]
) -> CurrentAccount:
    """The signed-in administrator; every other user is refused with 403 (REQ-AD-007).

    The role comes from the account row read for this request, so giving or taking it back
    takes effect at the next request (REQ-AD-006). The answer carries ``code`` so that clients
    tell it from other 403 answers (contracts/rest-api.md).
    """
    if not account.is_administrator:
        _log_refused(account, _operation_id(request), NOT_ADMINISTRATOR)
        raise ProblemError(
            403, "Not allowed", "This needs the administrator role.", code=NOT_ADMINISTRATOR
        )
    return account
