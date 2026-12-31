"""The changes that a setup's history entries hold (spec 014, data-model.md "Field codes").

One function per input. Each returns the list to pass to ``repository.touch``, empty when the
input keeps its value: then the setup did not change, gets no new version and no entry
(REQ-CH-006). Names are those from before the change (REQ-CH-004).
"""

from collections.abc import Iterable

from febio_platform.core.history import Change, change, changed
from febio_platform.simulation_setup.schemas import Fixation, Force, Movement


def _present(*changes: Change | None) -> list[Change]:
    return [item for item in changes if item is not None]


def setup_name(old: str, new: str) -> list[Change]:
    return _present(changed("setup.name", old, new))


def duplicated_from(original: str) -> list[Change]:
    return [change("setup.source", None, original)]


def part_name(old: str, new: str) -> list[Change]:
    return _present(changed("part.name", old, new, subject={"part": old}))


def mesh_size(part: str, old: float, new: float) -> list[Change]:
    return _present(changed("part.mesh_size", old, new, subject={"part": part}, unit="mm"))


def material(part: str, old: str | None, new: str | None) -> list[Change]:
    """Another material, or none. Also when both have the same name: the caller compared the
    stored copies (REQ-CH-012)."""
    return [change("part.material", old, new, subject={"part": part})]


def material_values(
    part: str, name: str, old_version: int | None, new_version: int
) -> list[Change]:
    """The copy of the same library material was updated to its current values."""
    subject = {"part": part, "material": name}
    return [change("part.material_values", old_version, new_version, subject=subject)]


def _directions(fixation: Fixation | None) -> list[str] | None:
    if fixation is None:
        return None
    return [axis for axis in ("x", "y", "z") if getattr(fixation, axis)]


def fixation(part: str, old: Fixation | None, new: Fixation | None) -> list[Change]:
    return _present(
        changed("part.fixation", _directions(old), _directions(new), subject={"part": part})
    )


def _vector(value: Movement | Force | None) -> dict[str, float] | None:
    match value:
        case Movement():
            return {"x": value.dx_mm, "y": value.dy_mm, "z": value.dz_mm}
        case Force():
            return {"x": value.fx_n, "y": value.fy_n, "z": value.fz_n}
        case None:
            return None


def movement(part: str, old: Movement | None, new: Movement | None) -> list[Change]:
    subject = {"part": part}
    return _present(
        changed("part.movement", _vector(old), _vector(new), subject=subject, unit="mm")
    )


def force(part: str, old: Force | None, new: Force | None) -> list[Change]:
    subject = {"part": part}
    return _present(changed("part.force", _vector(old), _vector(new), subject=subject, unit="N"))


def contact_created(part_a: str, part_b: str, friction: float) -> list[Change]:
    subject = {"part_a": part_a, "part_b": part_b}
    return [
        change("contact", None, "present", subject=subject),
        change("contact.friction", None, friction, subject=subject),
    ]


def contact_friction(part_a: str, part_b: str, old: float, new: float) -> list[Change]:
    subject = {"part_a": part_a, "part_b": part_b}
    return _present(changed("contact.friction", old, new, subject=subject))


def contact_deleted(part_a: str, part_b: str) -> list[Change]:
    subject = {"part_a": part_a, "part_b": part_b}
    return [change("contact", "present", None, subject=subject)]


def pending_file(old: str | None, new: str | None) -> list[Change]:
    """An upload, or the removal of a failed one; not the setup's geometry (REQ-CH-013)."""
    return [change("geometry.pending_file", old, new)]


def upload_taken_back(file: str) -> list[Change]:
    """The import of an uploaded file could not be started, so the upload was undone
    (REQ-CH-009)."""
    return [change("geometry.upload_taken_back", None, None, subject={"file": file})]


def geometry_imported(
    old_file: str | None,
    new_file: str,
    parts_before: int,
    parts_after: int,
    removed: Iterable[tuple[str, int]],
) -> list[Change]:
    """The import wrote the parts. ``removed`` counts the inputs that went with the old ones,
    by kind; kinds without any are left out (REQ-CH-014)."""
    return [
        change("geometry.file", old_file, new_file),
        change("geometry.parts", parts_before, parts_after),
        *(change(f"geometry.removed_{kind}", count, 0) for kind, count in removed if count),
    ]


def import_failed(file: str) -> list[Change]:
    return [change("geometry.import_failed", None, None, subject={"file": file})]
