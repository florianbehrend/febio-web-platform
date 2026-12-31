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

Spec 013 adds the administrator role and temporary passwords. The operations under ``/admin``
depend on :func:`require_administrator`. The account functions (:func:`add_account`,
:func:`set_temporary_password`, :func:`deactivate`, :func:`grant_administrator`, …) take an
account id and the caller's session and write no log event: the caller, the ``administration``
module or an account command, owns the transaction and writes the record entry in it
(specs/013-administrator-role/contracts/module-interfaces.md).

Spec 011: :func:`active_accounts` and ``accounts_router`` list the accounts a group manager can
choose from, without sign-in names (REQ-GR-011).
"""

from febio_platform.identity.internal.accounts import (
    account_active_state,
    account_by_sign_in_name,
    account_is_active,
    account_records,
    account_summaries,
    active_accounts,
    add_account,
    deactivate,
    display_names,
    find_account,
    find_account_record,
    grant_administrator,
    reactivate,
    revoke_administrator,
    set_permanent_password,
    set_temporary_password,
)
from febio_platform.identity.internal.body_guard import SessionBeforeBodyMiddleware
from febio_platform.identity.internal.csrf import CrossSiteRequestMiddleware
from febio_platform.identity.internal.dependencies import (
    PASSWORD_CHANGE_OPERATION_IDS,
    PasswordChangeRequired,
    current_account,
    require_administrator,
    require_session,
)
from febio_platform.identity.internal.errors import (
    AccountDeactivated,
    AccountIdNotFound,
    AccountNotFound,
    DuplicateSignInName,
    InvalidAccountField,
    LastAdministrator,
    PasswordRuleViolation,
)
from febio_platform.identity.internal.passwords import init_password_hashing
from febio_platform.identity.internal.protection import (
    PUBLIC_OPERATION_IDS,
    assert_all_routes_protected,
    include_protected,
    include_public,
)
from febio_platform.identity.internal.sessions import temporary_password_expires_at
from febio_platform.identity.router import accounts_router, public_router, router
from febio_platform.identity.schemas import (
    AccountChange,
    AccountOption,
    AccountRecord,
    AccountRef,
    AccountSummary,
    AccountView,
    ChangePasswordRequest,
    CurrentAccount,
    SessionView,
    SignInRequest,
)

__all__ = [
    "PASSWORD_CHANGE_OPERATION_IDS",
    "PUBLIC_OPERATION_IDS",
    "AccountChange",
    "AccountDeactivated",
    "AccountIdNotFound",
    "AccountNotFound",
    "AccountOption",
    "AccountRecord",
    "AccountSummary",
    "AccountRef",
    "AccountView",
    "ChangePasswordRequest",
    "CrossSiteRequestMiddleware",
    "SessionBeforeBodyMiddleware",
    "CurrentAccount",
    "DuplicateSignInName",
    "InvalidAccountField",
    "LastAdministrator",
    "PasswordChangeRequired",
    "PasswordRuleViolation",
    "SessionView",
    "SignInRequest",
    "account_by_sign_in_name",
    "account_active_state",
    "account_is_active",
    "account_summaries",
    "account_records",
    "accounts_router",
    "active_accounts",
    "add_account",
    "assert_all_routes_protected",
    "current_account",
    "deactivate",
    "display_names",
    "find_account",
    "find_account_record",
    "grant_administrator",
    "include_protected",
    "include_public",
    "init_password_hashing",
    "public_router",
    "reactivate",
    "require_administrator",
    "require_session",
    "revoke_administrator",
    "router",
    "set_permanent_password",
    "set_temporary_password",
    "temporary_password_expires_at",
]
