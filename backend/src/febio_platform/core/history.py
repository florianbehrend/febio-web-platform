"""What the history of a setup or material stores and returns (spec 014, research R1 to R3, R8).

Shared by the features that own a history table; imports no feature module. A change keeps a
stable field code and the names as they were, never a sentence: the frontend turns codes into the
words of the input screens (research R2).
"""

import re
from collections.abc import Mapping
from datetime import datetime
from typing import Final, Literal, TypedDict

from pydantic import BaseModel, Field

from febio_platform.core.errors import FieldError, ProblemError

#: ``None`` is a value that did not exist before, or does not afterwards (REQ-CH-002). An object
#: of numbers is a vector ``{x, y, z}``.
type HistoryValue = bool | float | str | list[str] | dict[str, float] | None

Kind = Literal[
    "created",
    "duplicated",
    "copied",
    "changed",
    "geometry_imported",
    "geometry_import_failed",
    "owner_transferred",
    "shared",
    "unshared",
    "baseline",
]
Source = Literal["request", "processing", "administrator", "system"]

#: The kinds whose entry says everything without a change (research R4).
KINDS_WITHOUT_CHANGES: Final = frozenset[Kind]({"created", "baseline"})

DEFAULT_PAGE_SIZE: Final = 50
MAX_PAGE_SIZE: Final = 200


class Change(TypedDict):
    """One input inside an entry (specs/014-change-history/data-model.md)."""

    field: str
    subject: dict[str, str]
    old: HistoryValue
    new: HistoryValue
    unit: str | None


def change(
    field: str,
    old: HistoryValue,
    new: HistoryValue,
    *,
    subject: Mapping[str, str] | None = None,
    unit: str | None = None,
) -> Change:
    """A change, also when the shown values are equal.

    Only for inputs whose stored data can change behind equal shown values, for example a file
    uploaded again under the same name (research R3).
    """
    return Change(field=field, subject=dict(subject or {}), old=old, new=new, unit=unit)


def changed(
    field: str,
    old: HistoryValue,
    new: HistoryValue,
    *,
    subject: Mapping[str, str] | None = None,
    unit: str | None = None,
) -> Change | None:
    """The change of an input whose shown value is the stored one; ``None`` when it is equal
    (REQ-CH-006)."""
    return None if old == new else change(field, old, new, subject=subject, unit=unit)


# As many digits as every bigint can hold; ASCII only, unlike ``str.isdigit``.
_CURSOR = re.compile(r"[1-9][0-9]{0,17}")


def encode_cursor(seq: int) -> str:
    """The cursor of the page after the entry ``seq`` (research R8)."""
    return str(seq)


def decode_cursor(cursor: str) -> int:
    """The entry a cursor names; 422 for one that this API did not return."""
    if _CURSOR.fullmatch(cursor) is None:
        message = "Send the next_cursor of the previous page."
        raise ProblemError(
            422,
            "Unprocessable Content",
            message,
            errors=[FieldError(field="query.cursor", message=message)],
        )
    return int(cursor)


class HistoryChange(BaseModel):
    """One input that changed, with its old and new value (REQ-CH-002)."""

    field: str = Field(description="Stable code of the input, for example `part.mesh_size`.")
    subject: dict[str, str] = Field(
        description="What the input belongs to, by the names it had then (REQ-CH-004)."
    )
    old: HistoryValue = Field(description="Value before; null when there was none.")
    new: HistoryValue = Field(description="Value afterwards; null when there is none.")
    unit: str | None


class HistoryEntryView(BaseModel):
    """One change of an item, as a signed-in user sees it (REQ-CH-001, REQ-CH-042)."""

    version: int = Field(description="The item's version after the change.")
    kind: Kind
    source: Source
    changed_by: str | None = Field(
        description="Display name; null when no account is recorded for the entry."
    )
    changed_by_deactivated: bool
    changed_by_me: bool
    changed_at: datetime
    changes: list[HistoryChange]


class HistoryPage(BaseModel):
    """Entries, newest first (REQ-CH-040)."""

    entries: list[HistoryEntryView]
    next_cursor: str | None = Field(
        description="Send as `cursor` for older entries; null on the last page."
    )
