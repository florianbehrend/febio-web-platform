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


class AccountIdNotFound(Exception):
    """No account has the given id (spec 013)."""


class LastAdministrator(Exception):
    """No other active administrator whose password is not temporary would remain (REQ-AD-004)."""

    def __init__(self) -> None:
        super().__init__(
            "The platform needs at least one active administrator whose password is not temporary."
        )


class AccountDeactivated(Exception):
    """The account is deactivated, so it cannot get the administrator role (REQ-AD-003)."""

    def __init__(self) -> None:
        super().__init__("A deactivated account cannot be an administrator.")


class SamePassword(Exception):
    """The new password is the temporary one the account must replace (REQ-AD-022)."""

    message = "The new password must differ from the temporary password."
