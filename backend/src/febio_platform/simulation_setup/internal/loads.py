"""Rules for loads and contacts that need no database (spec 003, data-model.md).

The service applies them after it has locked the setup row, so two requests at the same
moment cannot both pass a check (REQ-SI-096).
"""

import uuid

from febio_platform.simulation_setup.schemas import Fixation, Movement

#: Above this a coefficient of friction is reported as unusually high (REQ-SI-062).
FRICTION_HIGH_ABOVE = 1.0
FRICTION_HIGH_WARNING = (
    "A coefficient of friction above 1 is unusually high. Check that the value is intended."
)


def conflicting_directions(fixation: Fixation | None, movement: Movement | None) -> list[str]:
    """Directions that are both fixed and moved (REQ-SI-054); empty when there are none."""
    if fixation is None or movement is None:
        return []
    pairs = (
        ("x", fixation.x, movement.dx_mm),
        ("y", fixation.y, movement.dy_mm),
        ("z", fixation.z, movement.dz_mm),
    )
    return [name for name, fixed, moved in pairs if fixed and moved != 0]


def _named(directions: list[str]) -> tuple[str, str]:
    """``(["x", "y"]) -> ("x and y", "those directions")``."""
    if len(directions) == 1:
        return directions[0], "that direction"
    return f"{', '.join(directions[:-1])} and {directions[-1]}", "those directions"


def movement_refused(directions: list[str]) -> str:
    names, those = _named(directions)
    return f"The part is fixed in {names}. It cannot have a prescribed movement in {those}."


def fixation_refused(directions: list[str]) -> str:
    names, those = _named(directions)
    return f"The part has a prescribed movement in {names}. It cannot be fixed in {those}."


def contact_warnings(friction_coefficient: float) -> list[str]:
    """Warnings shown with a contact; they never stop it from being saved (REQ-SI-062)."""
    return [FRICTION_HIGH_WARNING] if friction_is_high(friction_coefficient) else []


def friction_is_high(friction_coefficient: float) -> bool:
    """The one place that decides it, for the contact list and the readiness report."""
    return friction_coefficient > FRICTION_HIGH_ABOVE


def ordered_pair(a: uuid.UUID, b: uuid.UUID) -> tuple[uuid.UUID, uuid.UUID]:
    """A pair is stored smaller ID first, so it is the same pair in either order."""
    return (a, b) if a < b else (b, a)
