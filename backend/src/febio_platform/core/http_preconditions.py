"""The version an item change is made on (spec 011, REQ-GR-052, REQ-GR-053, research R6).

Responses carry ``ETag: "<version>"``; a request that changes an existing item sends the same
value in ``If-Match``. :func:`if_match_version` only reads the header. The service of the item
compares, after it has decided access, so that someone who may not change the item gets that
refusal whatever version the request names (REQ-GR-055). Imports no feature module.
"""

import re
from datetime import datetime
from enum import Enum
from typing import Annotated, Any, Final, Literal

from fastapi import Depends, Header

from febio_platform.core.errors import PreconditionFailedProblem, Problem, ProblemError

ChangeSource = Literal["request", "processing"]


class _Special(Enum):
    NO_VERSION_CHECK = "no_version_check"
    MALFORMED_VERSION = "malformed_version"


#: Passed by operations that change none of an item's inputs, for example on a setup's mesh
#: (REQ-GR-054). Skips only the comparison of the version, never the access decision.
NO_VERSION_CHECK: Final = _Special.NO_VERSION_CHECK

#: The request has an ``If-Match`` that is not one quoted version. The service refuses it with
#: :class:`MalformedVersion`, after the access decision (REQ-GR-055).
MALFORMED_VERSION: Final = _Special.MALFORMED_VERSION

#: What a request names: a version, nothing or something malformed.
NamedVersion = int | None | Literal[_Special.MALFORMED_VERSION]

#: ``None``: the request names no version, which is refused (REQ-GR-052).
ExpectedVersion = NamedVersion | Literal[_Special.NO_VERSION_CHECK]

# A strong ETag with a number of at most 18 digits, which every integer type can hold.
_VERSION = re.compile(r'"([1-9][0-9]{0,17})"')


def etag(version: int) -> str:
    return f'"{version}"'


#: OpenAPI ``headers`` entry of an answer that names the item's version.
ETAG_HEADERS: dict[str, Any] = {
    "ETag": {
        "description": "The version of the item, to send in `If-Match` (REQ-GR-050).",
        "schema": {"type": "string", "examples": ['"7"']},
    }
}


def if_match_version(
    if_match: Annotated[
        str | None,
        Header(
            alias="If-Match",
            description=(
                "The version of the item this change was made on, in double quotes, as in the "
                "`ETag` of the last answer. Required: without it the answer is 428, with "
                "another version than the current one 412 (REQ-GR-052, REQ-GR-053)."
            ),
            examples=['"7"'],
        ),
    ] = None,
) -> NamedVersion:
    """The version in ``If-Match``, or ``None`` without the header.

    ``*`` and everything else that is not one quoted version is :data:`MALFORMED_VERSION`.
    """
    if if_match is None:
        return None
    match = _VERSION.fullmatch(if_match.strip())
    return MALFORMED_VERSION if match is None else int(match[1])


#: The parameter of an endpoint that changes an existing item.
IfMatch = Annotated[NamedVersion, Depends(if_match_version)]


class MalformedVersion(ProblemError):
    """``If-Match`` is not one quoted version (REQ-GR-052)."""

    def __init__(self) -> None:
        super().__init__(
            400, "Bad Request", 'If-Match must be one version in double quotes, for example "7".'
        )


class PreconditionRequired(ProblemError):
    """The request names no version (REQ-GR-052)."""

    def __init__(self) -> None:
        super().__init__(428, "Precondition Required", "Send the version of the item in If-Match.")


class PreconditionFailed(ProblemError):
    """The request names another version than the current one (REQ-GR-053)."""

    def __init__(
        self,
        *,
        current_version: int,
        last_changed_by: str | None,
        last_changed_at: datetime,
        last_changed_by_me: bool,
        last_change_source: ChangeSource,
        changes_since: int,
    ) -> None:
        super().__init__(
            412,
            "Precondition Failed",
            "The item was changed in the meantime. Your change was not saved.",
        )
        self.current_version = current_version
        #: Display name, never an ID or a sign-in name; ``None`` when it is not known.
        self.last_changed_by = last_changed_by
        self.last_changed_at = last_changed_at
        self.last_changed_by_me = last_changed_by_me
        self.last_change_source = last_change_source
        #: Entries of the item's history above the version the request named (REQ-CH-045).
        self.changes_since = changes_since

    def problem(self, *, instance: str, request_id: str | None) -> Problem:
        common = super().problem(instance=instance, request_id=request_id)
        return PreconditionFailedProblem(
            **common.model_dump(),
            current_version=self.current_version,
            last_changed_by=self.last_changed_by,
            last_changed_at=self.last_changed_at,
            last_changed_by_me=self.last_changed_by_me,
            last_change_source=self.last_change_source,
            changes_since=self.changes_since,
        )
