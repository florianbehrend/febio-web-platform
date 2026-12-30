"""Public schemas of the simulation module (spec 010, data-model.md)."""

import json
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict


class SettingsOrigin(StrEnum):
    """Where a run's settings came from (REQ-RN-010, REQ-RN-041, REQ-RN-044)."""

    DEFAULT = "default"
    SHARP_CORNER = "sharp_corner"
    USER = "user"


class RunSettings(BaseModel):
    """The settings one attempt is solved with (REQ-RN-010; values in research R10).

    The three fields a user may change are ``corner_radius_mm``, ``contact_penalty`` and
    ``max_step_mm`` (REQ-RN-044). Recorded with the run as canonical JSON.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    origin: SettingsOrigin
    analysis: Literal["static"] = "static"
    full_newton: bool = True
    displacement_tolerance: float = 0.001
    energy_tolerance: float = 0.01
    min_residual_n: float = 1e-6
    #: Factor a failed time step is cut back by.
    cutback: float = 0.5
    #: Largest time step of the second step, as travel of the moving part (mm).
    max_step_mm: float = 0.05
    contact: Literal["sliding-elastic"] = "sliding-elastic"
    contact_penalty: float = 500.0
    two_pass: bool = False
    #: Longest segment of a rigid part's profile (mm).
    segment_length_mm: float = 0.05
    #: Radius sharp corners of rigid profiles are rounded by; 0 leaves them (mm).
    corner_radius_mm: float = 0.0
    #: Friction during fitting and seating, at most (REQ-RN-009).
    initial_friction: float = 0.01

    def canonical_json(self) -> str:
        """Sorted keys, no spaces: the form fingerprints are taken of (research R6)."""
        return json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))


class Mark(BaseModel):
    """Why a run's result is not validated, in plain words (REQ-RN-065)."""

    model_config = ConfigDict(frozen=True)

    code: str
    text: str


class SharpCorner(BaseModel):
    """A sharp corner of a rigid part that a deformable part can reach (REQ-RN-013)."""

    model_config = ConfigDict(frozen=True)

    part_id: str
    r_mm: float
    z_mm: float
    #: Angle between the two profile segments at the corner, inside the part (degrees).
    angle_deg: float
