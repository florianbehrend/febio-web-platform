"""identity.display_names and identity.find_account (spec 006, contracts/module-interfaces.md).

REQ-OW-013 (owner's display name), REQ-OW-042 and REQ-OW-044 (transfer command lookups).
"""

import uuid

import pytest
from sqlalchemy import event

from febio_platform import identity
from febio_platform.core.db import get_engine, session_scope
from tests.integration.conftest import (
    MakeAccount,
    deactivate_account,
)

pytestmark = pytest.mark.integration


def test_req_ow_013_display_names_returns_names_of_active_and_deactivated_accounts(
    make_account: MakeAccount,
) -> None:
    make_account("anna@example.com", display_name="Anna Example")
    make_account("bert@example.com", display_name="Bert Example")
    deactivate_account("bert@example.com")
    anna = identity.find_account("anna@example.com").account_id
    bert = identity.find_account("bert@example.com").account_id

    assert identity.display_names({anna, bert}) == {anna: "Anna Example", bert: "Bert Example"}


def test_req_ow_013_display_names_omits_unknown_ids_and_runs_one_query(
    make_account: MakeAccount,
) -> None:
    make_account("anna@example.com", display_name="Anna Example")
    anna = identity.find_account("anna@example.com").account_id
    statements: list[str] = []

    def count(*args: object) -> None:
        statements.append(str(args[2]))

    event.listen(get_engine(), "before_cursor_execute", count)
    try:
        names = identity.display_names([anna, uuid.uuid4()])
        empty = identity.display_names([])
    finally:
        event.remove(get_engine(), "before_cursor_execute", count)

    assert names == {anna: "Anna Example"}
    assert empty == {}
    assert len([s for s in statements if s.lstrip().upper().startswith("SELECT")]) == 1


def test_req_ow_042_find_account_normalises_name_like_sign_in(make_account: MakeAccount) -> None:
    make_account("anna@example.com")

    found = identity.find_account("  ANNA@Example.com ")

    assert isinstance(found, identity.AccountRef)
    assert found.is_active is True
    assert found == identity.find_account("anna@example.com")


def test_req_ow_042_find_account_raises_account_not_found(make_account: MakeAccount) -> None:
    make_account("anna@example.com")

    with pytest.raises(identity.AccountNotFound):
        identity.find_account("nobody@example.com")


def test_req_ow_044_find_account_reports_is_active_false_for_deactivated(
    make_account: MakeAccount,
) -> None:
    make_account("bert@example.com")
    deactivate_account("bert@example.com")

    assert identity.find_account("bert@example.com").is_active is False


def test_req_ow_042_account_is_active_in_the_callers_transaction(make_account: MakeAccount) -> None:
    make_account("anna@example.com", display_name="Anna Example")
    make_account("bert@example.com", display_name="Bert Example")
    deactivate_account("bert@example.com")
    anna = identity.find_account("anna@example.com").account_id
    bert = identity.find_account("bert@example.com").account_id

    with session_scope() as session:
        assert identity.account_is_active(session=session, account_id=anna) is True
        assert identity.account_is_active(session=session, account_id=bert) is False
        assert identity.account_is_active(session=session, account_id=uuid.uuid4()) is False
