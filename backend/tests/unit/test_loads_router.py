"""US3 and US4 how the load and contact endpoints answer, with the service replaced.

Covers the mapping of errors to Problem Details (REQ-SI-053, REQ-SI-054, REQ-SI-061,
REQ-SI-063). The behaviour behind the endpoints is tested in tests/integration/.
"""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

from febio_platform.simulation_setup.internal import service
from febio_platform.simulation_setup.internal.errors import (
    ContactExists,
    ContactNotFound,
    ContactPartUnknown,
    LoadConflict,
    PartNotFound,
    SetupNotFound,
)
from febio_platform.simulation_setup.schemas import (
    ContactView,
    Dimensions,
    Fixation,
    Force,
    Movement,
    PartView,
)
from tests.conftest import TEST_ACCOUNT

SETUP_ID = uuid.uuid4()
PART_ID = uuid.uuid4()
OTHER_PART_ID = uuid.uuid4()
CONTACT_ID = uuid.uuid4()
PROBLEM = "application/problem+json"
PART_URL = f"/api/v1/setups/{SETUP_ID}/parts/{PART_ID}"
CONTACTS_URL = f"/api/v1/setups/{SETUP_ID}/contacts"

BODIES: dict[str, dict[str, Any]] = {
    "fixation": {"x": True, "y": False, "z": True},
    "movement": {"dx_mm": 0, "dy_mm": -4.0, "dz_mm": 0},
    "force": {"fx_n": 0, "fy_n": -120.5, "fz_n": 0},
}
CONTACT_BODY = {
    "part_a_id": str(PART_ID),
    "part_b_id": str(OTHER_PART_ID),
    "friction_coefficient": 0.05,
}


@pytest.fixture
def client(authenticated_client: TestClient) -> TestClient:
    """The setup routes need a session (spec 004, REQ-AU-011)."""
    return authenticated_client


def _part(**loads: Any) -> PartView:
    return PartView(
        part_id=PART_ID,
        body_id=uuid.uuid4(),
        name="Housing",
        dimensions_mm=Dimensions(x=21.84, y=4.48, z=21.84),
        volume_mm3=538.3,
        max_mesh_size_mm=0.45,
        held_stiff="fixation" in loads or "movement" in loads,
        **loads,
    )


def _contact(friction: float = 0.05) -> ContactView:
    return ContactView(
        contact_id=CONTACT_ID,
        part_a_id=PART_ID,
        part_b_id=OTHER_PART_ID,
        friction_coefficient=friction,
        warnings=[],
    )


def _raises(error: Exception) -> Any:
    def raising(*_: object, **__: object) -> Any:
        raise error

    return raising


def _all_load_functions(monkeypatch: pytest.MonkeyPatch, replacement: Any) -> None:
    for kind in BODIES:
        monkeypatch.setattr(service, f"set_{kind}", replacement)
        monkeypatch.setattr(service, f"remove_{kind}", replacement)


def test_req_si_050_051_052_the_endpoints_pass_validated_input_to_the_service(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    received: list[Any] = []

    def setter(kind: str) -> Any:
        def call(
            setup_id: uuid.UUID,
            part_id: uuid.UUID,
            data: Any,
            actor: uuid.UUID,
            expected_version: int | None,
        ) -> service.Versioned[PartView]:
            assert actor == TEST_ACCOUNT.account_id  # spec 006: the signed-in account acts
            received.append((setup_id, part_id, data))
            return service.Versioned(_part(**{kind: data}), 7)

        return call

    for kind in BODIES:
        monkeypatch.setattr(service, f"set_{kind}", setter(kind))
        monkeypatch.setattr(
            service, f"remove_{kind}", lambda *_, **__: service.Versioned(_part(), 8)
        )

    for kind, body in BODIES.items():
        stored = client.put(f"{PART_URL}/{kind}", json=body)
        assert (stored.status_code, stored.headers["ETag"]) == (200, '"7"')
        assert stored.json()[kind] == body
        assert stored.json()["held_stiff"] is (kind != "force")
        removed = client.delete(f"{PART_URL}/{kind}")
        assert (removed.status_code, removed.headers["ETag"]) == (200, '"8"')
        assert removed.json()[kind] is None
    assert received == [
        (SETUP_ID, PART_ID, Fixation(x=True, y=False, z=True)),
        (SETUP_ID, PART_ID, Movement(dx_mm=0, dy_mm=-4.0, dz_mm=0)),
        (SETUP_ID, PART_ID, Force(fx_n=0, fy_n=-120.5, fz_n=0)),
    ]


@pytest.mark.parametrize(
    ("kind", "body", "field"),
    [
        ("fixation", {"x": False, "y": False, "z": False}, "body"),
        ("movement", {"dx_mm": 0, "dy_mm": 0, "dz_mm": 0}, "body"),
        ("movement", {"dx_mm": "left", "dy_mm": 0, "dz_mm": 1}, "body.dx_mm"),
        ("force", {"fx_n": 0, "fy_n": 0, "fz_n": 0}, "body"),
    ],
)
def test_req_si_053_invalid_input_never_reaches_the_service(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    kind: str,
    body: dict[str, Any],
    field: str,
) -> None:
    _all_load_functions(monkeypatch, _raises(AssertionError("called")))
    response = client.put(f"{PART_URL}/{kind}", json=body)
    assert response.status_code == 422
    assert response.headers["content-type"].startswith(PROBLEM)
    assert [error["field"] for error in response.json()["errors"]] == [field]


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (SetupNotFound("x"), 404),
        (PartNotFound("x"), 404),
        (LoadConflict("The part is fixed in y."), 409),
    ],
)
def test_req_si_054_055_service_errors_become_problem_details(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, error: Exception, status: int
) -> None:
    _all_load_functions(monkeypatch, _raises(error))
    for kind, body in BODIES.items():
        responses = [client.put(f"{PART_URL}/{kind}", json=body)]
        if status == 404:
            responses.append(client.delete(f"{PART_URL}/{kind}"))
        for response in responses:
            assert response.status_code == status
            assert response.headers["content-type"].startswith(PROBLEM)
            if status == 409:
                assert response.json()["detail"] == str(error)


def test_req_si_060_063_the_contact_endpoints_return_what_the_service_gives(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        service, "create_contact", lambda *_, **__: service.Versioned(_contact(), 2)
    )
    monkeypatch.setattr(
        service,
        "update_contact",
        lambda setup_id, contact_id, friction, **_: service.Versioned(_contact(friction), 3),
    )
    deleted: list[tuple[uuid.UUID, ...]] = []
    monkeypatch.setattr(
        service,
        "delete_contact",
        lambda *ids, actor, expected_version: deleted.append((*ids, actor)) or 4,
    )

    created = client.post(CONTACTS_URL, json=CONTACT_BODY)
    assert (created.status_code, created.headers["ETag"]) == (201, '"2"')
    assert created.json() == {**CONTACT_BODY, "contact_id": str(CONTACT_ID), "warnings": []}
    changed = client.patch(f"{CONTACTS_URL}/{CONTACT_ID}", json={"friction_coefficient": 0.01})
    assert (changed.status_code, changed.json()["friction_coefficient"]) == (200, 0.01)
    removed = client.delete(f"{CONTACTS_URL}/{CONTACT_ID}")
    assert (removed.status_code, removed.content) == (204, b"")
    assert (changed.headers["ETag"], removed.headers["ETag"]) == ('"3"', '"4"')
    assert deleted == [(SETUP_ID, CONTACT_ID, TEST_ACCOUNT.account_id)]


def test_req_si_061_invalid_contacts_never_reach_the_service(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "create_contact", _raises(AssertionError("called")))
    monkeypatch.setattr(service, "update_contact", _raises(AssertionError("called")))
    same = client.post(CONTACTS_URL, json={**CONTACT_BODY, "part_b_id": str(PART_ID)})
    assert same.status_code == 422
    assert same.json()["errors"] == [
        {"field": "body.part_b_id", "message": "Choose two different parts."}
    ]
    negative = client.patch(f"{CONTACTS_URL}/{CONTACT_ID}", json={"friction_coefficient": -0.1})
    assert [e["field"] for e in negative.json()["errors"]] == ["body.friction_coefficient"]


def test_req_si_061_063_contact_errors_become_problem_details(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "create_contact", _raises(ContactExists("Already there.")))
    exists = client.post(CONTACTS_URL, json=CONTACT_BODY)
    assert (exists.status_code, exists.json()["detail"]) == (409, "Already there.")
    assert exists.headers["content-type"].startswith(PROBLEM)

    monkeypatch.setattr(
        service, "create_contact", _raises(ContactPartUnknown(["part_a_id", "part_b_id"]))
    )
    unknown = client.post(CONTACTS_URL, json=CONTACT_BODY)
    assert unknown.status_code == 422
    assert [e["field"] for e in unknown.json()["errors"]] == ["body.part_a_id", "body.part_b_id"]

    for error in (SetupNotFound("x"), ContactNotFound("x")):
        for name in ("create_contact", "update_contact", "delete_contact"):
            monkeypatch.setattr(service, name, _raises(error))
        responses = [
            client.patch(f"{CONTACTS_URL}/{CONTACT_ID}", json={"friction_coefficient": 0.1}),
            client.delete(f"{CONTACTS_URL}/{CONTACT_ID}"),
        ]
        if isinstance(error, SetupNotFound):
            responses.append(client.post(CONTACTS_URL, json=CONTACT_BODY))
        for response in responses:
            assert response.status_code == 404
            assert response.headers["content-type"].startswith(PROBLEM)
