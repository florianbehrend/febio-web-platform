"""Names of setups and parts (REQ-SI-003, REQ-SI-006, REQ-SI-021, REQ-SI-023)."""

from collections.abc import Collection, Sequence

MAX_NAME_LENGTH = 100
COPY_SUFFIX = " copy"


def normalise_name(name: str) -> str:
    """Trim the name and check that 1 to 100 characters remain."""
    trimmed = name.strip()
    if not trimmed:
        raise ValueError("The name must not be empty.")
    if len(trimmed) > MAX_NAME_LENGTH:
        raise ValueError(f"The name must have at most {MAX_NAME_LENGTH} characters.")
    return trimmed


def copy_name(name: str, taken: Collection[str] = ()) -> str:
    """Default name of a duplicated setup (REQ-SI-006), as for a copied material.

    The name followed by "copy"; if a setup is called that already, "copy 2", "copy 3" …
    A name that would become too long is shortened, so the default is always a valid name.
    """
    number = 1
    while True:
        suffix = COPY_SUFFIX if number == 1 else f"{COPY_SUFFIX} {number}"
        candidate = name[: MAX_NAME_LENGTH - len(suffix)].rstrip() + suffix
        if candidate not in taken:
            return candidate
        number += 1


def initial_part_names(source_names: Sequence[str | None]) -> list[str]:
    """Names for the parts of a new geometry, in body order (REQ-SI-021).

    The name from the file is used when there is one, otherwise ``Part <n>``. A name that is
    already taken, ignoring letter case, gets `` (2)``, `` (3)`` … appended.
    """
    taken: set[str] = set()
    names: list[str] = []
    for position, source in enumerate(source_names, start=1):
        base = (source or "").strip() or f"Part {position}"
        candidate = base[:MAX_NAME_LENGTH]
        number = 2
        while candidate.lower() in taken:
            suffix = f" ({number})"
            candidate = base[: MAX_NAME_LENGTH - len(suffix)] + suffix
            number += 1
        taken.add(candidate.lower())
        names.append(candidate)
    return names


def format_limit_mm(limit: float) -> str:
    """An upper limit in mm as it is stated in a message: four decimals, never rounded up.

    The stated value must itself be accepted (REQ-SI-072), so 12.3456789 is "12.3456", not
    "12.3457". A limit below the last shown digit is stated in full.
    """
    shown = round(limit, 4)
    if shown > limit:
        shown = round(shown - 1e-4, 4)
    if not 0 < shown <= limit:
        return f"{limit:g}"
    return f"{shown:.4f}".rstrip("0").rstrip(".")
