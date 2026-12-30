"""Run settings: defaults, sharp-corner settings and the user's three fields (spec 010)."""

import json

import pytest

from febio_platform.simulation import (
    DEFAULT_SETTINGS,
    SHARP_CORNER_SETTINGS,
    RunSettings,
    SettingsOrigin,
    SettingsOutOfRange,
    user_settings,
)


def test_req_rn_010_default_settings() -> None:
    """REQ-RN-010: every value of research R10 (ADR-014)."""
    s = DEFAULT_SETTINGS
    assert s.origin is SettingsOrigin.DEFAULT
    assert s.analysis == "static"
    assert s.full_newton is True
    assert s.displacement_tolerance == 0.001
    assert s.energy_tolerance == 0.01
    assert s.min_residual_n == 1e-6
    assert s.cutback == 0.5
    assert s.max_step_mm == 0.05
    assert s.contact == "sliding-elastic"
    assert s.contact_penalty == 500
    assert s.two_pass is False
    assert s.segment_length_mm == 0.05
    assert s.corner_radius_mm == 0.0
    assert s.initial_friction == 0.01


def test_req_rn_010_settings_canonical_json() -> None:
    """The settings are recorded with the run as canonical JSON (REQ-RN-010, REQ-RN-011)."""
    text = DEFAULT_SETTINGS.canonical_json()
    assert text == RunSettings.model_validate_json(text).canonical_json()
    assert list(json.loads(text)) == sorted(json.loads(text))
    with pytest.raises(ValueError, match="frozen"):
        DEFAULT_SETTINGS.contact_penalty = 1  # type: ignore[misc]


def test_req_rn_041_sharp_corner_settings() -> None:
    """REQ-RN-041: corner radius 0.1 mm, segments ≤ 0.03 mm, penalty 100, two-pass (#117)."""
    s = SHARP_CORNER_SETTINGS
    assert s.origin is SettingsOrigin.SHARP_CORNER
    assert s.corner_radius_mm == 0.1
    assert s.segment_length_mm == 0.03
    assert s.contact_penalty == 100
    assert s.two_pass is True
    # everything else is the default
    same = {"origin", "corner_radius_mm", "segment_length_mm", "contact_penalty", "two_pass"}
    for name, value in DEFAULT_SETTINGS.model_dump().items():
        if name not in same:
            assert getattr(s, name) == value, name


def test_req_rn_044_user_limits() -> None:
    """REQ-RN-044: three fields with limits; out of range names the limit."""
    s = user_settings(
        SHARP_CORNER_SETTINGS, corner_radius_mm=0.2, contact_penalty=50, max_step_mm=0.02
    )
    assert s.origin is SettingsOrigin.USER
    assert (s.corner_radius_mm, s.contact_penalty, s.max_step_mm) == (0.2, 50, 0.02)
    # every other field keeps the sharp-corner value
    assert s.segment_length_mm == 0.03
    assert s.two_pass is True
    # the limits themselves are allowed
    user_settings(SHARP_CORNER_SETTINGS, corner_radius_mm=0, contact_penalty=10, max_step_mm=0.005)
    user_settings(
        SHARP_CORNER_SETTINGS, corner_radius_mm=0.5, contact_penalty=1000, max_step_mm=0.1
    )
    for field, value, limit in (
        ("corner_radius_mm", 0.51, "0 to 0.5 mm"),
        ("corner_radius_mm", -0.1, "0 to 0.5 mm"),
        ("contact_penalty", 9, "10 to 1000"),
        ("contact_penalty", 1001, "10 to 1000"),
        ("max_step_mm", 0.004, "0.005 to 0.1 mm"),
        ("max_step_mm", 0.2, "0.005 to 0.1 mm"),
    ):
        values = {"corner_radius_mm": 0.1, "contact_penalty": 100.0, "max_step_mm": 0.05}
        values[field] = value
        with pytest.raises(SettingsOutOfRange, match=limit) as caught:
            user_settings(SHARP_CORNER_SETTINGS, **values)
        assert caught.value.field == field
