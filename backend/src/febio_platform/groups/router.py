"""HTTP endpoints of the groups module (spec 011, contracts/rest-api.md).

Every signed-in user reads groups and creates them; only managers change one, except that every
member may leave (REQ-GR-001, REQ-GR-006, REQ-GR-009, REQ-GR-010).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response

from febio_platform import identity
from febio_platform.core.errors import ProblemError, problem_responses
from febio_platform.groups.internal import service
from febio_platform.groups.internal.errors import (
    AccountInactive,
    AccountUnknown,
    GroupNameTaken,
    GroupNotFound,
    LastManager,
    MemberNotFound,
    NotGroupManager,
)
from febio_platform.groups.schemas import (
    GroupDetail,
    GroupManagerInput,
    GroupNameInput,
    GroupSummary,
)

router = APIRouter(prefix="/api/v1/groups", tags=["groups"])

SignedIn = Annotated[identity.CurrentAccount, Depends(identity.current_account)]

NOT_MANAGER_MESSAGE = "Only a manager of this group can change it."
LAST_MANAGER_MESSAGE = "Name another manager first, or delete the group."
INACTIVE_MESSAGE = "This account is deactivated."


@contextmanager
def _problems(group_id: UUID | None = None, account_id: UUID | None = None) -> Iterator[None]:
    """Turn the module's exceptions into Problem Details (research R5)."""
    try:
        yield
    except GroupNotFound:
        raise ProblemError(404, "Not Found", f"Group {group_id} does not exist.") from None
    except AccountUnknown:
        raise ProblemError(404, "Not Found", f"Account {account_id} does not exist.") from None
    except MemberNotFound:
        raise ProblemError(
            404, "Not Found", f"Account {account_id} is not a member of this group."
        ) from None
    except NotGroupManager:
        raise ProblemError(403, "Forbidden", NOT_MANAGER_MESSAGE) from None
    except LastManager:
        raise ProblemError(409, "Conflict", LAST_MANAGER_MESSAGE) from None
    except GroupNameTaken as exc:
        raise ProblemError(409, "Conflict", str(exc)) from None
    except AccountInactive:
        raise ProblemError(422, "Unprocessable Content", INACTIVE_MESSAGE) from None


@router.get(
    "",
    operation_id="listGroups",
    summary="List all groups, the signed-in user's first, then by name (REQ-GR-010)",
    response_model=list[GroupSummary],
)
def list_groups(account: SignedIn) -> list[GroupSummary]:
    return service.list_groups(viewer=account.account_id)


@router.post(
    "",
    operation_id="createGroup",
    summary="Create a group; the caller is its only member and manager (REQ-GR-001)",
    status_code=201,
    response_model=GroupDetail,
    responses=problem_responses(409, 422),
)
def create_group(data: GroupNameInput, account: SignedIn) -> GroupDetail:
    with _problems():
        return service.create_group(data.name, actor=account.account_id)


@router.get(
    "/{group_id}",
    operation_id="getGroup",
    summary="A group with its members by display name (REQ-GR-010)",
    response_model=GroupDetail,
    responses=problem_responses(404, 422),
)
def read_group(group_id: UUID, account: SignedIn) -> GroupDetail:
    with _problems(group_id):
        return service.get_group(group_id, viewer=account.account_id)


@router.patch(
    "/{group_id}",
    operation_id="renameGroup",
    summary="Rename a group, as a manager (REQ-GR-004)",
    response_model=GroupDetail,
    responses=problem_responses(403, 404, 409, 422),
)
def rename_group(group_id: UUID, data: GroupNameInput, account: SignedIn) -> GroupDetail:
    with _problems(group_id):
        return service.rename_group(group_id, data.name, actor=account.account_id)


@router.delete(
    "/{group_id}",
    operation_id="deleteGroup",
    summary="Delete a group and every sharing with it, as a manager (REQ-GR-008)",
    description="The setups and materials shared with the group stay with their owners.",
    status_code=204,
    responses=problem_responses(403, 404, 422),
)
def delete_group(group_id: UUID, account: SignedIn) -> Response:
    with _problems(group_id):
        service.delete_group_as_manager(group_id, actor=account.account_id)
    return Response(status_code=204)


@router.put(
    "/{group_id}/members/{account_id}",
    operation_id="addGroupMember",
    summary="Add an active account to a group, as a manager (REQ-GR-004, REQ-GR-005)",
    description="Changes nothing for an account that already is a member.",
    response_model=GroupDetail,
    responses=problem_responses(403, 404, 422),
)
def add_group_member(group_id: UUID, account_id: UUID, account: SignedIn) -> GroupDetail:
    with _problems(group_id, account_id):
        return service.add_member(group_id, account_id, actor=account.account_id)


@router.patch(
    "/{group_id}/members/{account_id}",
    operation_id="setGroupManager",
    summary="Make a member a manager or stop them being one, as a manager (REQ-GR-004)",
    response_model=GroupDetail,
    responses=problem_responses(403, 404, 409, 422),
)
def set_group_manager(
    group_id: UUID, account_id: UUID, data: GroupManagerInput, account: SignedIn
) -> GroupDetail:
    with _problems(group_id, account_id):
        return service.set_manager(group_id, account_id, data.manager, actor=account.account_id)


@router.delete(
    "/{group_id}/members/{account_id}",
    operation_id="removeGroupMember",
    summary="Remove a member as a manager, or leave the group (REQ-GR-004, REQ-GR-006)",
    description="With the caller's own account every member leaves the group.",
    status_code=204,
    responses=problem_responses(403, 404, 409, 422),
)
def remove_group_member(group_id: UUID, account_id: UUID, account: SignedIn) -> Response:
    with _problems(group_id, account_id):
        service.remove_member(group_id, account_id, actor=account.account_id)
    return Response(status_code=204)
