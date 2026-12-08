"""Identity: accounts, sessions and sign-in; the only module that knows about authentication.

Public interface: see ``specs/004-user-auth/contracts/identity-module.md``. Other modules use
only the names exported here; everything else is in ``internal/`` (ADR-006). Layer: below the
feature modules and above ``core`` (research R9), so every feature may import this module's
public surface, but this module never imports a feature.

The composition root adds routers only with :func:`include_protected` or
:func:`include_public` and calls :func:`assert_all_routes_protected` at the end of
``create_app``. Later features get the signed-in account with
``Depends(identity.current_account)``. Features that show or check an item's owner use
:func:`display_names`; the ownership transfer command uses :func:`find_account` and
:func:`account_is_active` (spec 006).
"""

from febio_platform.identity.internal.accounts import (
    account_is_active,
    create_account,
    deactivate_account,
    display_names,
    find_account,
    list_accounts,
    reactivate_account,
    set_password,
)
from febio_platform.identity.internal.body_guard import SessionBeforeBodyMiddleware
from febio_platform.identity.internal.csrf import CrossSiteRequestMiddleware
from febio_platform.identity.internal.dependencies import current_account, require_session
from febio_platform.identity.internal.errors import (
    AccountNotFound,
    DuplicateSignInName,
    InvalidAccountField,
    PasswordRuleViolation,
)
from febio_platform.identity.internal.passwords import init_password_hashing
from febio_platform.identity.internal.protection import (
    PUBLIC_OPERATION_IDS,
    assert_all_routes_protected,
    include_protected,
    include_public,
)
from febio_platform.identity.router import public_router, router
from febio_platform.identity.schemas import (
    AccountRecord,
    AccountRef,
    AccountView,
    ChangePasswordRequest,
    CurrentAccount,
    SessionView,
    SignInRequest,
)

__all__ = [
    "PUBLIC_OPERATION_IDS",
    "AccountNotFound",
    "AccountRecord",
    "AccountRef",
    "AccountView",
    "ChangePasswordRequest",
    "CrossSiteRequestMiddleware",
    "SessionBeforeBodyMiddleware",
    "CurrentAccount",
    "DuplicateSignInName",
    "InvalidAccountField",
    "PasswordRuleViolation",
    "SessionView",
    "SignInRequest",
    "account_is_active",
    "assert_all_routes_protected",
    "create_account",
    "current_account",
    "deactivate_account",
    "display_names",
    "find_account",
    "include_protected",
    "include_public",
    "init_password_hashing",
    "list_accounts",
    "public_router",
    "reactivate_account",
    "require_session",
    "router",
    "set_password",
]
