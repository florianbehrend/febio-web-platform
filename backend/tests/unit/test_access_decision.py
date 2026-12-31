"""US3 who may do what with an item (spec 011, research R4)."""

import uuid

import pytest

from febio_platform.core.ownership import Access, Need, allows, decide

ANNA, BERT, CLARA = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
O_RING_TEAM, MATERIALS_TEAM = uuid.uuid4(), uuid.uuid4()
SHARED = {O_RING_TEAM}


def test_req_gr_030_member_may_change() -> None:
    access = decide(ANNA, SHARED, BERT, {O_RING_TEAM, MATERIALS_TEAM})
    assert access is Access.MEMBER
    assert allows(access, Need.CHANGE, owner_active=True)


def test_req_gr_031_member_may_not_delete() -> None:
    assert not allows(Access.MEMBER, Need.DELETE, owner_active=True)


def test_req_gr_032_member_may_not_share() -> None:
    assert not allows(Access.MEMBER, Need.SHARE, owner_active=True)


@pytest.mark.parametrize("need", Need)
def test_req_gr_020_owner_may_do_everything(need: Need) -> None:
    # Also when the owner is a member of the group (spec, "Edge Cases").
    for groups in (set[uuid.UUID](), {O_RING_TEAM}):
        access = decide(ANNA, SHARED, ANNA, groups)
        assert access is Access.OWNER
        assert allows(access, need, owner_active=True)


@pytest.mark.parametrize("need", Need)
def test_req_gr_033_outsider_and_member_of_another_group_may_do_nothing(need: Need) -> None:
    for groups in (set[uuid.UUID](), {MATERIALS_TEAM}):
        access = decide(ANNA, SHARED, CLARA, groups)
        assert access is Access.OUTSIDER
        assert not allows(access, need, owner_active=True)


def test_req_gr_035_members_keep_changing_while_the_owner_is_deactivated() -> None:
    assert allows(Access.MEMBER, Need.CHANGE, owner_active=False)


@pytest.mark.parametrize("access", Access)
@pytest.mark.parametrize("need", [Need.DELETE, Need.SHARE])
def test_req_gr_035_nobody_deletes_or_shares_while_the_owner_is_deactivated(
    access: Access, need: Need
) -> None:
    assert not allows(access, need, owner_active=False)


def test_req_gr_036_item_without_owner_is_outsider_for_everyone() -> None:
    for actor in (ANNA, BERT):
        assert decide(None, SHARED, actor, {O_RING_TEAM}) is Access.OUTSIDER
