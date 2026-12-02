"""Argon2id password hashing and password rules (ADR-010, research R3/R4, REQ-AU-026, REQ-AU-052).

The hasher uses argon2-cffi's defaults (RFC 9106 second recommended option). Passwords arrive
as ``SecretStr`` and are unwrapped only right before hashing or verifying.
"""

import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from pydantic import SecretStr

from febio_platform.identity.internal.errors import PasswordRuleViolation

MIN_LENGTH = 12
MAX_LENGTH = 128

_hasher = PasswordHasher()
_dummy_hash: str | None = None


def hash_password(password: SecretStr) -> str:
    """Return the Argon2id PHC string for ``password``."""
    return _hasher.hash(password.get_secret_value())


def verify_password(password_hash: str, password: SecretStr) -> bool:
    """True if ``password`` matches ``password_hash``; False for a mismatch or a broken hash."""
    try:
        return bool(_hasher.verify(password_hash, password.get_secret_value()))
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    """True if the hash was made with other parameters than the current defaults."""
    return _hasher.check_needs_rehash(password_hash)


def init_password_hashing() -> None:
    """Compute the dummy hash used for unknown accounts once (research R4)."""
    _get_dummy_hash()


def _get_dummy_hash() -> str:
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = _hasher.hash(secrets.token_urlsafe(32))
    return _dummy_hash


def verify_dummy(password: SecretStr) -> None:
    """Spend the time of one real verification; never succeeds (REQ-AU-003)."""
    verify_password(_get_dummy_hash(), password)


def check_password_rules(password: SecretStr, sign_in_name: str) -> None:
    """Raise :class:`PasswordRuleViolation` for the first broken rule (data-model.md)."""
    value = password.get_secret_value()
    if len(value) < MIN_LENGTH:
        raise PasswordRuleViolation(
            "too_short", f"The password must have at least {MIN_LENGTH} characters."
        )
    if len(value) > MAX_LENGTH:
        raise PasswordRuleViolation(
            "too_long", f"The password must have at most {MAX_LENGTH} characters."
        )
    if value.casefold() == sign_in_name.strip().casefold():
        raise PasswordRuleViolation(
            "same_as_sign_in_name", "The password must not be the sign-in name."
        )
