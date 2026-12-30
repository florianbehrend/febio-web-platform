"""Default, sharp-corner and user settings of a run (REQ-RN-010, REQ-RN-041, REQ-RN-044)."""

from febio_platform.simulation.schemas import RunSettings, SettingsOrigin

#: The measured defaults of ADR-014 (research R10).
DEFAULT_SETTINGS = RunSettings(origin=SettingsOrigin.DEFAULT)

#: The retry measured in #117: rounded corners, finer profiles, softer two-pass contact.
SHARP_CORNER_SETTINGS = RunSettings(
    origin=SettingsOrigin.SHARP_CORNER,
    corner_radius_mm=0.1,
    segment_length_mm=0.03,
    contact_penalty=100.0,
    two_pass=True,
)

#: The fields a user may change, with their limits and units (REQ-RN-044).
USER_LIMITS: dict[str, tuple[float, float, str]] = {
    "corner_radius_mm": (0.0, 0.5, " mm"),
    "contact_penalty": (10.0, 1000.0, ""),
    "max_step_mm": (0.005, 0.1, " mm"),
}


class SettingsOutOfRange(ValueError):
    """A user value outside its limit; the message names the limit (REQ-RN-044)."""

    def __init__(self, field: str, value: float) -> None:
        low, high, unit = USER_LIMITS[field]
        super().__init__(f"{field} must be {low:g} to {high:g}{unit}, got {value:g}")
        self.field = field
        self.low = low
        self.high = high


def user_settings(
    base: RunSettings, *, corner_radius_mm: float, contact_penalty: float, max_step_mm: float
) -> RunSettings:
    """``base`` with the user's three values; every other field keeps the value of ``base``."""
    values = {
        "corner_radius_mm": float(corner_radius_mm),
        "contact_penalty": float(contact_penalty),
        "max_step_mm": float(max_step_mm),
    }
    for field, value in values.items():
        low, high, _ = USER_LIMITS[field]
        if not low <= value <= high:
            raise SettingsOutOfRange(field, value)
    return base.model_copy(update={**values, "origin": SettingsOrigin.USER})
