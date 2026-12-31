"""HTTP endpoints under ``/api/v1/admin``
(specs/013-administrator-role/contracts/rest-api.md).

Include the router with ``identity.include_protected``. Every operation depends on
``identity.require_administrator`` (REQ-AD-007) and has an entry in
``backend/tests/administration_requests.py``; CI fails otherwise (REQ-AD-091).
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from febio_platform import identity
from febio_platform.administration.internal import accounts, ownership
from febio_platform.administration.internal.record import list_entries
from febio_platform.administration.schemas import (
    AdminAccountView,
    AdminCreateAccountRequest,
    AdminTemporaryPasswordRequest,
    OwnershipOverview,
    RecordEntryView,
    RecordPage,
    TransferCounts,
    TransferSelection,
)
from febio_platform.core.config import Settings
from febio_platform.core.db import session_scope
from febio_platform.core.errors import problem_responses
from febio_platform.identity import AccountRecord, CurrentAccount

router = APIRouter(prefix="/api/v1/admin", tags=["administration"])

Administrator = Annotated[CurrentAccount, Depends(identity.require_administrator)]

_NOT_ALLOWED = 'Needs the administrator role; every other user gets 403 "Not allowed" (REQ-AD-007).'
_RECORDED = (
    " Writes one entry in the administration record and one log event, also when it is "
    "refused (REQ-AD-060, REQ-AD-064)."
)


def _view(request: Request, account: AccountRecord) -> AdminAccountView:
    settings: Settings = request.app.state.settings
    return AdminAccountView(
        account_id=account.account_id,
        sign_in_name=account.sign_in_name,
        display_name=account.display_name,
        is_active=account.is_active,
        is_administrator=account.is_administrator,
        must_change_password=account.must_change_password,
        temporary_password_expires_at=identity.temporary_password_expires_at(
            account.temporary_password_set_at, settings
        ),
        created_at=account.created_at,
        last_sign_in_at=account.last_sign_in_at,
    )


@router.get(
    "/accounts",
    operation_id="adminListAccounts",
    summary="List all accounts",
    description=(
        "All accounts ordered by sign-in name, with their state and no password data "
        "(REQ-AD-010). " + _NOT_ALLOWED + " Writes no record entry (REQ-AD-068)."
    ),
    response_model=list[AdminAccountView],
    responses=problem_responses(403),
)
def list_accounts(request: Request, _administrator: Administrator) -> list[AdminAccountView]:
    return [_view(request, account) for account in accounts.list_accounts()]


@router.post(
    "/accounts",
    operation_id="adminCreateAccount",
    summary="Create an account with a temporary password",
    description=(
        "Creates an active account that is not an administrator. The account must change "
        "the password at its first sign-in (REQ-AD-011, REQ-AD-020). " + _NOT_ALLOWED + _RECORDED
    ),
    status_code=201,
    response_model=AdminAccountView,
    responses={
        201: {"description": "The account was created."},
        **problem_responses(403, 409, 422),
    },
)
def create_account(
    body: AdminCreateAccountRequest, request: Request, administrator: Administrator
) -> AdminAccountView:
    account = accounts.create_account(
        administrator, body.sign_in_name, body.display_name, body.temporary_password
    )
    return _view(request, account)


@router.put(
    "/accounts/{account_id}/temporary-password",
    operation_id="adminSetTemporaryPassword",
    summary="Set a temporary password for another account",
    description=(
        'Replaces the password, ends all sessions of the account and marks it "must change '
        "password\" (REQ-AD-012, REQ-AD-020). Refused with 409 for the administrator's own "
        "account (REQ-AD-014). " + _NOT_ALLOWED + _RECORDED
    ),
    response_model=AdminAccountView,
    responses=problem_responses(403, 404, 409, 422),
)
def set_temporary_password(
    account_id: UUID,
    body: AdminTemporaryPasswordRequest,
    request: Request,
    administrator: Administrator,
) -> AdminAccountView:
    account = accounts.set_temporary_password(administrator, account_id, body.temporary_password)
    return _view(request, account)


@router.post(
    "/accounts/{account_id}/deactivate",
    operation_id="adminDeactivateAccount",
    summary="Deactivate another account",
    description=(
        "The account can no longer sign in, its sessions end and it loses the administrator "
        "role (REQ-AD-013, REQ-AD-005). Refused with 409 for the administrator's own account "
        "(REQ-AD-014) and when no active administrator would remain (REQ-AD-004). "
        + _NOT_ALLOWED
        + _RECORDED
    ),
    response_model=AdminAccountView,
    responses=problem_responses(403, 404, 409),
)
def deactivate_account(
    account_id: UUID, request: Request, administrator: Administrator
) -> AdminAccountView:
    return _view(request, accounts.deactivate_account(administrator, account_id))


@router.post(
    "/accounts/{account_id}/reactivate",
    operation_id="adminReactivateAccount",
    summary="Reactivate a deactivated account",
    description=(
        "The account can sign in again. Its old sessions stay ended and the administrator "
        "role does not come back (REQ-AD-013, REQ-AD-005). " + _NOT_ALLOWED + _RECORDED
    ),
    response_model=AdminAccountView,
    responses=problem_responses(403, 404),
)
def reactivate_account(
    account_id: UUID, request: Request, administrator: Administrator
) -> AdminAccountView:
    return _view(request, accounts.reactivate_account(administrator, account_id))


@router.put(
    "/accounts/{account_id}/administrator",
    operation_id="adminGrantAdministrator",
    summary="Give an account the administrator role",
    description=(
        "Takes effect at the account's next request (REQ-AD-003, REQ-AD-006). Refused with "
        "409 for a deactivated account. " + _NOT_ALLOWED + _RECORDED
    ),
    response_model=AdminAccountView,
    responses=problem_responses(403, 404, 409),
)
def grant_administrator(
    account_id: UUID, request: Request, administrator: Administrator
) -> AdminAccountView:
    return _view(request, accounts.grant_administrator(administrator, account_id))


@router.delete(
    "/accounts/{account_id}/administrator",
    operation_id="adminRevokeAdministrator",
    summary="Take the administrator role back",
    description=(
        "Takes effect at the account's next request (REQ-AD-003, REQ-AD-006). Refused with "
        "409 when no active administrator would remain (REQ-AD-004). " + _NOT_ALLOWED + _RECORDED
    ),
    response_model=AdminAccountView,
    responses=problem_responses(403, 404, 409),
)
def revoke_administrator(
    account_id: UUID, request: Request, administrator: Administrator
) -> AdminAccountView:
    return _view(request, accounts.revoke_administrator(administrator, account_id))


@router.get(
    "/record",
    operation_id="adminListRecord",
    summary="Read the administration record",
    description=(
        "What administrators and server commands did, newest first, in pages (REQ-AD-062). "
        "There is no operation that changes or deletes an entry (REQ-AD-063). "
        + _NOT_ALLOWED
        + " Writes no record entry (REQ-AD-068)."
    ),
    response_model=RecordPage,
    responses=problem_responses(403, 422),
)
def list_record(
    _administrator: Administrator,
    limit: Annotated[int, Query(ge=1, le=200, description="Entries per page.")] = 50,
    cursor: Annotated[
        str | None,
        Query(pattern=r"^[0-9]{1,18}$", description="`next_cursor` of the page before."),
    ] = None,
) -> RecordPage:
    with session_scope() as session:
        entries, next_cursor = list_entries(
            session, limit=limit, cursor=int(cursor) if cursor is not None else None
        )
        return RecordPage(
            entries=[
                RecordEntryView(
                    entry_id=entry.id,
                    created_at=entry.created_at,
                    actor_kind=entry.actor_kind,
                    actor_name=entry.actor_name,
                    action=entry.action,
                    target_kind=entry.target_kind,
                    target_name=entry.target_name,
                    details=entry.details,
                    outcome=entry.outcome,
                    reason=entry.reason,
                )
                for entry in entries
            ],
            next_cursor=str(next_cursor) if next_cursor is not None else None,
        )


_TRANSFER_RULES = (
    "The source is one setup or material whose owner is deactivated or missing, every item "
    "of a deactivated account, or every item without an owner (REQ-AD-030); otherwise 409 "
    "with the reason `owner_active`. The new owner is an active account and not the caller's "
    "own (REQ-AD-032, REQ-AD-035). "
)


@router.get(
    "/ownership",
    operation_id="adminOwnershipOverview",
    summary="List the items without an active owner",
    description=(
        "The deactivated accounts that own items, with the numbers of setups and materials, "
        "and the numbers of items without an owner (REQ-AD-033). "
        + _NOT_ALLOWED
        + " Writes no record entry (REQ-AD-068)."
    ),
    response_model=OwnershipOverview,
    responses=problem_responses(403),
)
def ownership_overview(_administrator: Administrator) -> OwnershipOverview:
    return ownership.overview()


@router.post(
    "/ownership/transfers/preview",
    operation_id="adminPreviewTransfer",
    summary="Count what a transfer would move",
    description=(
        "How many setups and materials the selection contains (REQ-AD-031). Refused like "
        "the transfer itself. " + _TRANSFER_RULES + _NOT_ALLOWED + " Changes nothing and "
        "writes no record entry, also when it is refused (REQ-AD-068)."
    ),
    response_model=TransferCounts,
    responses=problem_responses(403, 404, 409, 422),
)
def preview_transfer(administrator: Administrator, body: TransferSelection) -> TransferCounts:
    return ownership.preview(administrator, body)


@router.post(
    "/ownership/transfers",
    operation_id="adminTransferOwnership",
    summary="Give items a new owner",
    description=(
        "Moves every selected item or none and answers how many setups and materials moved "
        "(REQ-AD-030, REQ-AD-031, REQ-AD-034). "
        + _TRANSFER_RULES
        + _NOT_ALLOWED
        + _RECORDED
        + " A transfer that moves nothing writes no entry (REQ-AD-069)."
    ),
    response_model=TransferCounts,
    responses=problem_responses(403, 404, 409, 422),
)
def transfer_ownership(administrator: Administrator, body: TransferSelection) -> TransferCounts:
    return ownership.transfer(administrator, body)
