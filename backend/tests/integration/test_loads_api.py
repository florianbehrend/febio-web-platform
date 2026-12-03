"""US3 fixations, prescribed movements and forces (REQ-SI-050 to REQ-SI-059)."""

import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from febio_platform.core.db import session_scope
from febio_platform.simulation_setup.internal.models import Fixation, Force, PrescribedMovement
from tests.integration.geometry_helpers import create_setup, get_setup, upload
from tests.integration.loads_helpers import (
    PROBLEM,
    load_url,
    part,
    part_ids,
    setup_with_three_parts,
)

pytestmark = pytest.mark.integration

FIXED = {"x": True, "y": True, "z": True}
MOVE_DOWN = {"dx_mm": 0, "dy_mm": -4.0, "dz_mm": 0}
PUSH = {"fx_n": 0, "fy_n": -120.5, "fz_n": 0}
KINDS: list[tuple[str, dict[str, Any], dict[str, Any], str]] = [
    ("fixation", FIXED, {"x": False, "y": True, "z": False}, "fixation_"),
    ("movement", MOVE_DOWN, {"dx_mm": 1.5, "dy_mm": 0, "dz_mm": -2}, "movement_"),
    ("force", PUSH, {"fx_n": 10, "fy_n": 0, "fz_n": 0.25}, "force_"),
]
TABLES = {"fixation": Fixation, "movement": PrescribedMovement, "force": Force}


@pytest.fixture
def setup_id(
    api: TestClient, fixture_file: Callable[[str], Path], run_jobs: Callable[[], list[uuid.UUID]]
) -> str:
    return setup_with_three_parts(api, fixture_file, run_jobs)


def rows(kind: str) -> int:
    with session_scope() as s:
        return s.scalar(select(func.count()).select_from(TABLES[kind])) or 0


def test_req_si_056_parts_start_without_loads(api: TestClient, setup_id: str) -> None:
    for view in get_setup(api, setup_id)["parts"]:
        assert (view["fixation"], view["movement"], view["force"]) == (None, None, None)
        assert view["held_stiff"] is False


@pytest.mark.parametrize(("kind", "first", "second", "_"), KINDS, ids=[k[0] for k in KINDS])
def test_req_si_050_051_052_055_059_set_replace_and_remove(
    api: TestClient, setup_id: str, kind: str, first: dict[str, Any], second: dict[str, Any], _: str
) -> None:
    before = get_setup(api, setup_id)
    target = before["parts"][0]
    url = load_url(setup_id, target["part_id"], kind)

    stored = api.put(url, json=first)
    assert stored.status_code == 200
    held = kind != "force"  # REQ-SI-057, REQ-SI-058
    assert stored.json() == {**target, kind: first, "held_stiff": held}
    assert part(api, setup_id, target["part_id"])[kind] == first  # stored exactly
    assert get_setup(api, setup_id)["updated_at"] > before["updated_at"]

    replaced = api.put(url, json=second)  # REQ-SI-059: the second replaces the first
    assert replaced.status_code == 200
    assert replaced.json()[kind] == second
    assert rows(kind) == 1

    removed = api.delete(url)
    assert removed.status_code == 200
    assert removed.json() == target
    assert rows(kind) == 0
    assert api.delete(url).status_code == 200  # removing what is not there is not an error


def test_req_si_056_the_setup_lists_all_three_per_part(api: TestClient, setup_id: str) -> None:
    seating, housing, ring = part_ids(api, setup_id)
    assert api.put(load_url(setup_id, seating, "fixation"), json=FIXED).status_code == 200
    assert api.put(load_url(setup_id, housing, "movement"), json=MOVE_DOWN).status_code == 200
    assert api.put(load_url(setup_id, ring, "force"), json=PUSH).status_code == 200
    assert api.put(load_url(setup_id, housing, "force"), json=PUSH).status_code == 200

    listed = [
        (view["fixation"], view["movement"], view["force"], view["held_stiff"])
        for view in get_setup(api, setup_id)["parts"]
    ]
    assert listed == [
        (FIXED, None, None, True),
        (None, MOVE_DOWN, PUSH, True),
        (None, None, PUSH, False),
    ]


def test_req_si_057_058_held_stiff_follows_fixation_and_movement(
    api: TestClient, setup_id: str
) -> None:
    target = part_ids(api, setup_id)[0]

    def held() -> bool:
        stiff: bool = part(api, setup_id, target)["held_stiff"]
        return stiff

    api.put(load_url(setup_id, target, "force"), json=PUSH)
    assert held() is False  # a force alone does not hold the part stiff
    api.put(load_url(setup_id, target, "fixation"), json={"x": True, "y": False, "z": False})
    assert held() is True
    api.put(load_url(setup_id, target, "movement"), json=MOVE_DOWN)
    api.delete(load_url(setup_id, target, "fixation"))
    assert held() is True  # the movement still holds it
    api.delete(load_url(setup_id, target, "movement"))
    assert held() is False


def test_req_si_054_a_movement_in_a_fixed_direction_is_refused(
    api: TestClient, setup_id: str
) -> None:
    target = part_ids(api, setup_id)[0]
    api.put(load_url(setup_id, target, "fixation"), json={"x": False, "y": True, "z": False})

    refused = api.put(load_url(setup_id, target, "movement"), json=MOVE_DOWN)
    assert refused.status_code == 409
    assert refused.headers["content-type"].startswith(PROBLEM)
    assert "fixed in y" in refused.json()["detail"]
    assert part(api, setup_id, target)["movement"] is None

    # A movement in the directions that are free is accepted.
    sideways = {"dx_mm": 2.0, "dy_mm": 0, "dz_mm": -1.0}
    assert api.put(load_url(setup_id, target, "movement"), json=sideways).status_code == 200
    assert part(api, setup_id, target)["movement"] == sideways


def test_req_si_054_fixing_a_moved_direction_is_refused(api: TestClient, setup_id: str) -> None:
    target = part_ids(api, setup_id)[1]
    api.put(load_url(setup_id, target, "movement"), json={"dx_mm": 1, "dy_mm": -4.0, "dz_mm": 0})

    refused = api.put(load_url(setup_id, target, "fixation"), json=FIXED)
    assert refused.status_code == 409
    assert refused.headers["content-type"].startswith(PROBLEM)
    assert "movement in x and y" in refused.json()["detail"]
    assert part(api, setup_id, target)["fixation"] is None

    only_z = {"x": False, "y": False, "z": True}
    assert api.put(load_url(setup_id, target, "fixation"), json=only_z).status_code == 200
    # The rule is per part: another part may be fixed in y.
    other = part_ids(api, setup_id)[0]
    assert api.put(load_url(setup_id, other, "fixation"), json=FIXED).status_code == 200


def test_req_si_054_replacing_an_entry_is_checked_against_the_other(
    api: TestClient, setup_id: str
) -> None:
    target = part_ids(api, setup_id)[0]
    api.put(load_url(setup_id, target, "fixation"), json={"x": True, "y": False, "z": False})
    api.put(load_url(setup_id, target, "movement"), json=MOVE_DOWN)
    assert api.put(load_url(setup_id, target, "fixation"), json=FIXED).status_code == 409
    assert part(api, setup_id, target)["fixation"] == {"x": True, "y": False, "z": False}
    # A force never conflicts.
    assert api.put(load_url(setup_id, target, "force"), json=PUSH).status_code == 200


@pytest.mark.parametrize(
    ("kind", "body", "field"),
    [
        ("fixation", {"x": False, "y": False, "z": False}, "body"),
        ("fixation", {"x": True, "y": "yes", "z": False}, "body.y"),
        ("movement", {"dx_mm": 0, "dy_mm": 0, "dz_mm": 0}, "body"),
        ("movement", {"dx_mm": 0, "dy_mm": "down", "dz_mm": 0}, "body.dy_mm"),
        ("movement", {"dx_mm": 0, "dy_mm": -4}, "body.dz_mm"),
        ("force", {"fx_n": 0, "fy_n": 0, "fz_n": 0}, "body"),
        ("force", {"fx_n": 1, "fy_n": 1, "fz_n": 1, "torque": 2}, "body.torque"),
    ],
)
def test_req_si_050_053_invalid_entries_are_not_saved_and_name_the_reason(
    api: TestClient, setup_id: str, kind: str, body: dict[str, Any], field: str
) -> None:
    target = part_ids(api, setup_id)[0]
    response = api.put(load_url(setup_id, target, kind), json=body)
    assert response.status_code == 422
    assert response.headers["content-type"].startswith(PROBLEM)
    [error] = response.json()["errors"]
    assert error["field"] == field
    assert error["message"]
    assert part(api, setup_id, target)[kind] is None


def test_req_si_053_values_that_are_not_finite_numbers_are_refused(
    api: TestClient, setup_id: str
) -> None:
    target = part_ids(api, setup_id)[0]
    response = api.put(
        load_url(setup_id, target, "movement"),
        content='{"dx_mm": NaN, "dy_mm": Infinity, "dz_mm": 1}',
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422
    assert part(api, setup_id, target)["movement"] is None


@pytest.mark.parametrize(("kind", "body", "_s", "_p"), KINDS, ids=[k[0] for k in KINDS])
def test_req_si_055_unknown_setups_and_parts_are_not_found(
    api: TestClient, setup_id: str, kind: str, body: dict[str, Any], _s: Any, _p: str
) -> None:
    target = part_ids(api, setup_id)[0]
    other_setup = create_setup(api, "Other")
    for url in (
        load_url(str(uuid.uuid4()), target, kind),
        load_url(setup_id, str(uuid.uuid4()), kind),
        load_url(other_setup, target, kind),  # a part of another setup
    ):
        for response in (api.put(url, json=body), api.delete(url)):
            assert response.status_code == 404
            assert response.headers["content-type"].startswith(PROBLEM)
    assert rows(kind) == 0


def test_req_si_018_a_new_geometry_removes_the_loads(
    api: TestClient,
    setup_id: str,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
) -> None:
    target = part_ids(api, setup_id)[0]
    api.put(load_url(setup_id, target, "fixation"), json={"x": True, "y": False, "z": False})
    api.put(load_url(setup_id, target, "movement"), json=MOVE_DOWN)
    api.put(load_url(setup_id, target, "force"), json=PUSH)
    assert upload(api, setup_id, fixture_file("assembly.step"), replace=True).status_code == 202
    assert part(api, setup_id, target)["force"] == PUSH  # kept until the new file is ready
    run_jobs()
    assert [rows(kind) for kind in TABLES] == [0, 0, 0]
    assert all(not view["held_stiff"] for view in get_setup(api, setup_id)["parts"])


def test_req_si_004_deleting_the_setup_removes_its_loads(api: TestClient, setup_id: str) -> None:
    target = part_ids(api, setup_id)[0]
    api.put(load_url(setup_id, target, "fixation"), json=FIXED)
    api.put(load_url(setup_id, target, "force"), json=PUSH)
    assert api.delete(f"/api/v1/setups/{setup_id}").status_code == 204
    assert [rows(kind) for kind in TABLES] == [0, 0, 0]


def test_req_si_055_changes_are_logged(
    api: TestClient, setup_id: str, log_capture: list[dict[str, object]]
) -> None:
    target = part_ids(api, setup_id)[0]
    for kind, body, _second, _prefix in KINDS:
        if kind == "movement":
            api.delete(load_url(setup_id, target, "fixation"))
        api.put(load_url(setup_id, target, kind), json=body)
    for kind in ("movement", "force"):
        api.delete(load_url(setup_id, target, kind))
    changes = [
        (entry["change"], entry["part_id"])
        for entry in log_capture
        if entry.get("event") == "setup_changed"
        and str(entry.get("change")).startswith(("fixation", "movement", "force"))
    ]
    assert changes == [
        ("fixation_set", target),
        ("fixation_removed", target),
        ("movement_set", target),
        ("force_set", target),
        ("movement_removed", target),
        ("force_removed", target),
    ]


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity"])
def test_req_si_053_the_database_refuses_values_that_are_not_finite(
    api: TestClient, setup_id: str, value: str
) -> None:
    target = uuid.UUID(part_ids(api, setup_id)[0])
    for row in (
        PrescribedMovement(part_id=target, dx_mm=float(value), dy_mm=1.0, dz_mm=0.0),
        Force(part_id=target, fx_n=1.0, fy_n=0.0, fz_n=float(value)),
    ):
        with pytest.raises(IntegrityError, match="finite"), session_scope() as s:
            s.add(row)
