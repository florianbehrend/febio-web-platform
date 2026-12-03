"""Password hashing and password rules (REQ-AU-003, REQ-AU-026, REQ-AU-052, ADR-010)."""

import pytest
from pydantic import SecretStr

from febio_platform.identity.internal import passwords
from febio_platform.identity.internal.errors import PasswordRuleViolation

NAME = "anna.example@example.com"


def _violation(password: str, sign_in_name: str = NAME) -> PasswordRuleViolation:
    with pytest.raises(PasswordRuleViolation) as exc:
        passwords.check_password_rules(SecretStr(password), sign_in_name)
    return exc.value


def test_req_au_052_password_with_11_characters_is_too_short() -> None:
    assert _violation("a" * 11).rule_id == "too_short"


def test_req_au_052_password_with_12_characters_is_accepted() -> None:
    passwords.check_password_rules(SecretStr("a" * 12), NAME)


def test_req_au_052_password_with_129_characters_is_too_long() -> None:
    assert _violation("a" * 129).rule_id == "too_long"
    passwords.check_password_rules(SecretStr("a" * 128), NAME)


def test_req_au_052_password_equal_to_sign_in_name_in_any_case_is_rejected() -> None:
    assert _violation("ANNA.Example@Example.COM").rule_id == "same_as_sign_in_name"


def test_req_au_052_length_counts_unicode_code_points() -> None:
    passwords.check_password_rules(SecretStr("ä" * 12), NAME)
    assert _violation("ä" * 11).rule_id == "too_short"


def test_req_au_052_rule_messages_match_data_model() -> None:
    assert _violation("a" * 11).message == "The password must have at least 12 characters."
    assert _violation("a" * 129).message == "The password must have at most 128 characters."
    assert _violation(NAME).message == "The password must not be the sign-in name."


def test_req_au_052_violation_never_contains_the_password() -> None:
    violation = _violation("secret-pw-1")
    assert "secret-pw-1" not in str(violation)
    assert "secret-pw-1" not in repr(violation)


def test_req_au_026_hash_is_argon2id_phc_string() -> None:
    hashed = passwords.hash_password(SecretStr("correct horse battery"))
    assert hashed.startswith("$argon2id$")
    assert "correct horse battery" not in hashed


def test_req_au_026_verify_accepts_right_and_rejects_wrong_password() -> None:
    hashed = passwords.hash_password(SecretStr("correct horse battery"))
    assert passwords.verify_password(hashed, SecretStr("correct horse battery")) is True
    assert passwords.verify_password(hashed, SecretStr("wrong horse battery")) is False
    assert passwords.verify_password("not-a-hash", SecretStr("correct horse battery")) is False


def test_req_au_026_needs_rehash_detects_weaker_parameters() -> None:
    from argon2 import PasswordHasher

    weak = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash("correct horse battery")
    assert passwords.needs_rehash(weak) is True
    assert passwords.needs_rehash(passwords.hash_password(SecretStr("x" * 12))) is False


def test_req_au_003_dummy_verification_always_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    passwords.init_password_hashing()
    real = passwords._hasher
    calls: list[str] = []

    class Spy:
        def verify(self, hash: str, password: str) -> bool:
            calls.append(hash)
            return real.verify(hash, password)

    monkeypatch.setattr(passwords, "_hasher", Spy())
    assert passwords.verify_dummy(SecretStr("any password at all")) is None
    assert len(calls) == 1  # exactly one verification, like a wrong password
    assert calls[0].startswith("$argon2id$")
