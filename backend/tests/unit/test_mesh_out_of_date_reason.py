"""The out-of-date reason names each changed part and input (REQ-ME-051)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from febio_platform.simulation_setup.internal.mesh_state import (
    build_fingerprint,
    out_of_date_message,
)

RING = UUID(int=2)
HOUSING = UUID(int=3)
NAMES = {RING: "O-Ring", HOUSING: "Housing"}


def _fingerprint(**changes: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "geometry_id": UUID(int=1),
        "parts": [(RING, 0.1), (HOUSING, 0.4)],
        "sector_angle_deg": 3.0,
        "kind": "sector",
        "axis_name": "y",
        "loads_along_axis": True,
        "axis_origin": (0.0, 0.0, 0.0),
    }
    return build_fingerprint(**{**values, **changes})


def test_req_me_051_reason_names_the_part_and_both_mesh_sizes() -> None:
    message = out_of_date_message(
        _fingerprint(), _fingerprint(parts=[(RING, 0.2), (HOUSING, 0.4)]), NAMES
    )
    assert "maximum mesh size of O-Ring (0.1 mm to 0.2 mm)" in message
    assert "Housing" not in message
    assert message.endswith("Generate the mesh again.")


def test_req_me_051_reason_names_every_change() -> None:
    message = out_of_date_message(
        _fingerprint(),
        _fingerprint(
            parts=[(RING, 0.2), (HOUSING, 0.5)], sector_angle_deg=5.0, loads_along_axis=False
        ),
        NAMES,
    )
    assert "O-Ring" in message
    assert "Housing" in message
    assert "sector angle (3° to 5°)" in message
    assert "direction of a movement or force" in message


def test_req_me_051_reason_names_a_changed_geometry_and_set_of_parts() -> None:
    message = out_of_date_message(
        _fingerprint(), _fingerprint(geometry_id=UUID(int=9), parts=[(RING, 0.1)]), NAMES
    )
    assert "geometry" in message
    assert "set of parts" in message


def test_req_me_051_reason_without_a_known_change_is_still_readable() -> None:
    message = out_of_date_message(None, _fingerprint(), {})
    assert message == "An input of the mesh has changed. Generate the mesh again."
