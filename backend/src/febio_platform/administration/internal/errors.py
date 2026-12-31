"""Refusals of the administration operations
(specs/013-administrator-role/contracts/rest-api.md, "Refusals")."""

from febio_platform.core.errors import FieldError, ProblemError


class Refused(Exception):
    """An action the rules do not allow. It changes nothing; the caller rolls back, writes
    the ``refused`` entry with :attr:`reason` and answers with :meth:`problem`."""

    def __init__(
        self,
        reason: str,
        status: int,
        title: str,
        detail: str,
        *,
        field_error: FieldError | None = None,
    ) -> None:
        super().__init__(detail)
        self.reason = reason
        self.status = status
        self.title = title
        self.detail = detail
        self.field_error = field_error

    def problem(self) -> ProblemError:
        if self.field_error is not None:
            return ProblemError(self.status, self.title, self.detail, errors=[self.field_error])
        return ProblemError(self.status, self.title, self.detail)


def not_found() -> Refused:
    return Refused("not_found", 404, "Account not found", "This account does not exist.")


def own_account(detail: str) -> Refused:
    return Refused("own_account", 409, "Own account", detail)


def last_administrator() -> Refused:
    return Refused(
        "last_administrator",
        409,
        "Last administrator",
        "The platform needs at least one active administrator whose password is not temporary.",
    )


def target_deactivated() -> Refused:
    return Refused(
        "target_deactivated",
        409,
        "Account deactivated",
        "A deactivated account cannot be an administrator. Reactivate it first.",
    )


def duplicate_sign_in_name() -> Refused:
    return Refused(
        "duplicate_sign_in_name",
        409,
        "Sign-in name taken",
        "An account with this sign-in name already exists.",
    )


def password_rule(message: str) -> Refused:
    return Refused(
        "password_rule",
        422,
        "Unprocessable Content",
        "The request contains invalid fields.",
        field_error=FieldError(field="temporary_password", message=message),
    )
