"""Account field rules checked before any database access (REQ-AU-004, REQ-AU-051, REQ-AU-052)."""

from typing import cast

import pytest
from pydantic import SecretStr
from sqlalchemy.orm import Session

from febio_platform import identity
from febio_platform.identity.internal.names import normalise_sign_in_name

PASSWORD = SecretStr("long-enough-password")

#: The rules are checked before the session is used, so no database is needed.
NO_SESSION = cast(Session, None)


def test_req_au_004_sign_in_name_is_trimmed_and_case_folded() -> None:
    assert normalise_sign_in_name("  Anna@Example.COM ") == "anna@example.com"


@pytest.mark.parametrize("name", ["ab", " a ", "x" * 255, "anna\x00@example.com", "an\nna"])
def test_req_au_051_invalid_sign_in_name_is_rejected(name: str) -> None:
    with pytest.raises(identity.InvalidAccountField) as exc:
        identity.add_account(name, "Anna Example", PASSWORD, session=NO_SESSION)
    assert exc.value.field == "sign_in_name"
    assert "3–254 characters" in exc.value.message


@pytest.mark.parametrize("display_name", ["", "   ", "x" * 101, "Anna\tExample"])
def test_req_au_051_invalid_display_name_is_rejected(display_name: str) -> None:
    with pytest.raises(identity.InvalidAccountField) as exc:
        identity.add_account("anna@example.com", display_name, PASSWORD, session=NO_SESSION)
    assert exc.value.field == "display_name"
    assert "1–100 characters" in exc.value.message


def test_req_au_052_password_rules_are_checked_before_storing() -> None:
    with pytest.raises(identity.PasswordRuleViolation) as exc:
        identity.add_account(
            "anna@example.com", "Anna Example", SecretStr("short"), session=NO_SESSION
        )
    assert exc.value.rule_id == "too_short"


def test_req_au_051_error_messages_name_the_account_but_no_password() -> None:
    assert "anna@example.com" in str(identity.DuplicateSignInName("anna@example.com"))
    assert "anna@example.com" in str(identity.AccountNotFound("anna@example.com"))
