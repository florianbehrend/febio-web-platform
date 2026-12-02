"""Errors raised by the identity module (contracts/identity-module.md).

Messages never contain a password, hash or session secret (REQ-AU-064).
"""


class DuplicateSignInName(Exception):
    """The sign-in name is already used (after normalisation, REQ-AU-004)."""

    def __init__(self, sign_in_name: str) -> None:
        super().__init__(f"An account with the sign-in name {sign_in_name} already exists.")


class AccountNotFound(Exception):
    """No account has the given sign-in name."""

    def __init__(self, sign_in_name: str) -> None:
        super().__init__(f"No account with the sign-in name {sign_in_name} exists.")


class PasswordRuleViolation(Exception):
    """A password rule from data-model.md is broken (REQ-AU-052)."""

    def __init__(self, rule_id: str, message: str) -> None:
        super().__init__(message)
        self.rule_id = rule_id
        self.message = message


class SignInFailed(Exception):
    """Unknown sign-in name, wrong password or deactivated account; deliberately one error
    for all three (REQ-AU-002)."""


class CurrentPasswordIncorrect(Exception):
    """The current password given to change the password is wrong (REQ-AU-029)."""


class ServiceUnavailable(Exception):
    """The account store is unreachable (REQ-AU-006)."""


class InvalidAccountField(Exception):
    """The sign-in name or display name breaks a rule."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field
        self.message = message
