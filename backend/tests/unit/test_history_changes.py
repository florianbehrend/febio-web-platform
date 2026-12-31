"""What a history entry stores and how its pages are cut (spec 014, research R2, R3, R8)."""

import pytest

from febio_platform.core.errors import ProblemError
from febio_platform.core.history import change, changed, decode_cursor, encode_cursor


@pytest.mark.parametrize("value", [0.05, "Housing", ["x", "z"], {"x": 0.0, "y": -4.0}, None])
def test_req_ch_006_changed_returns_none_for_equal_values(value: object) -> None:
    assert changed("part.name", value, value) is None  # type: ignore[arg-type]


def test_req_ch_006_change_keeps_equal_values() -> None:
    """For the cases where the stored data changes behind equal shown values (R3)."""
    assert change("geometry.parts", 3, 3) == {
        "field": "geometry.parts",
        "subject": {},
        "old": 3,
        "new": 3,
        "unit": None,
    }


def test_req_ch_002_changed_keeps_subject_and_unit() -> None:
    assert changed("part.mesh_size", 0.2, 0.1, subject={"part": "Seal"}, unit="mm") == {
        "field": "part.mesh_size",
        "subject": {"part": "Seal"},
        "old": 0.2,
        "new": 0.1,
        "unit": "mm",
    }


def test_req_ch_040_cursor_round_trip_and_malformed_cursor_is_422() -> None:
    assert decode_cursor(encode_cursor(8812)) == 8812
    for malformed in ("", "0", "-1", "1.5", "abc", "1 OR 1=1", "9" * 19, "٣"):
        with pytest.raises(ProblemError) as refused:
            decode_cursor(malformed)
        assert refused.value.status == 422
        assert refused.value.errors is not None
        assert refused.value.errors[0].field == "query.cursor"
