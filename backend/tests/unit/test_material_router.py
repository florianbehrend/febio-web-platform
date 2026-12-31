"""US2 how the material endpoints answer, with the service replaced (no database needed).

Covers the mapping of errors to Problem Details (REQ-SI-035, REQ-SI-037, REQ-SI-042,
REQ-SI-045). The behaviour behind the endpoints is tested in tests/integration/.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

from febio_platform.materials import (
    STEEL_ID,
    MaterialNameTaken,
    MaterialNotFound,
    MaterialReadOnly,
    NotMaterialOwner,
)
from febio_platform.materials.internal import service
from febio_platform.materials.schemas import MaterialInput, MaterialModel, MaterialView
from febio_platform.simulation_setup.internal import service as setup_service
from febio_platform.simulation_setup.internal.errors import (
    MaterialUnknown,
    PartNotFound,
    SetupNotFound,
)

NOW = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
URL = "/api/v1/materials"
PROBLEM = "application/problem+json"
BODY: dict[str, Any] = {
    "name": "NBR 70",
    "model": "neo_hooke",
    "density_kg_m3": 1250,
    "parameters": {"c10_mpa": 0.92, "bulk_modulus_mpa": 183.0},
}
MATERIAL_ID = uuid.uuid4()


@pytest.fixture
def client(authenticated_client: TestClient) -> TestClient:
    """The material routes need a session (spec 004, REQ-AU-011)."""
    return authenticated_client


def _view(data: MaterialInput | None = None, material_id: uuid.UUID = MATERIAL_ID) -> MaterialView:
    data = data or MaterialInput.model_validate(BODY)
    return MaterialView(
        material_id=material_id,
        name=data.name,
        model=data.model,
        density_kg_m3=data.density_kg_m3,
        parameters=data.parameters,
        predefined=False,
        estimated_from_shore_a=data.estimated_from_shore_a,
        version=1,
        created_at=NOW,
        updated_at=NOW,
        last_changed_by="Anna Example",
        last_changed_at=NOW,
        last_changed_by_me=True,
        owner_display_name="Anna Example",
        owner_is_active=True,
        may_change=True,
        warnings=[],
    )


def _raises(error: Exception) -> Any:
    def raising(*_: object, **__: object) -> Any:
        raise error

    return raising


def test_req_si_033_the_endpoints_pass_validated_input_to_the_service(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "list_materials", lambda *, viewer: [_view()])
    monkeypatch.setattr(
        service, "get_material", lambda material_id, *, viewer: _view(None, material_id)
    )
    monkeypatch.setattr(service, "create_material", lambda data, *, actor: _view(data))
    monkeypatch.setattr(
        service,
        "update_material",
        lambda material_id, data, *, actor, expected_version: _view(data),
    )
    monkeypatch.setattr(service, "copy_material", lambda material_id, *, actor: _view())
    monkeypatch.setattr(
        service, "delete_material", lambda material_id, *, actor, expected_version: None
    )

    assert [m["name"] for m in client.get(URL).json()] == ["NBR 70"]
    created = client.post(URL, json={**BODY, "name": "  NBR 70 "})
    assert created.status_code == 201
    assert (created.json()["name"], created.json()["model"]) == ("NBR 70", MaterialModel.NEO_HOOKE)
    assert client.get(f"{URL}/{MATERIAL_ID}").json()["material_id"] == str(MATERIAL_ID)
    assert client.put(f"{URL}/{MATERIAL_ID}", json=BODY).status_code == 200
    assert client.post(f"{URL}/{MATERIAL_ID}/copy").status_code == 201
    deleted = client.delete(f"{URL}/{MATERIAL_ID}")
    assert (deleted.status_code, deleted.content) == (204, b"")


def test_req_si_034_invalid_input_never_reaches_the_service(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "create_material", _raises(AssertionError("called")))
    response = client.post(URL, json={**BODY, "parameters": {"c10_mpa": 0}})
    assert response.status_code == 422
    assert sorted(error["field"] for error in response.json()["errors"]) == [
        "body.parameters.bulk_modulus_mpa",
        "body.parameters.c10_mpa",
    ]


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (MaterialNotFound("x"), 404),
        (MaterialReadOnly("Make a copy and change the copy."), 403),
        (MaterialNameTaken("Another material already has this name."), 409),
        (NotMaterialOwner("x"), 403),
    ],
)
def test_req_si_035_037_service_errors_become_problem_details(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, error: Exception, status: int
) -> None:
    for name in ("get_material", "create_material", "update_material", "delete_material"):
        monkeypatch.setattr(service, name, _raises(error))
    monkeypatch.setattr(service, "copy_material", _raises(MaterialNotFound("x")))

    responses = [client.put(f"{URL}/{STEEL_ID}", json=BODY)]
    if status != 409:
        responses.append(client.delete(f"{URL}/{STEEL_ID}"))
    if status == 404:
        responses += [client.get(f"{URL}/{STEEL_ID}"), client.post(f"{URL}/{STEEL_ID}/copy")]
    if status == 409:
        responses.append(client.post(URL, json=BODY))
    for response in responses:
        assert response.status_code == status
        assert response.headers["content-type"].startswith(PROBLEM)
        if isinstance(error, NotMaterialOwner):
            # REQ-OW-020, REQ-OW-051: a fixed message that names nobody.
            assert response.json()["detail"] == (
                "Only the owner of this material can change it. Copy it to make your own version."
            )
        elif status != 404:
            assert response.json()["detail"] == str(error)


def test_req_si_041_042_the_estimate_needs_no_database(client: TestClient) -> None:
    response = client.post(f"{URL}/estimate-from-hardness", json={"shore_a": 50})
    assert response.status_code == 200
    assert response.json()["c10_mpa"] == 0.409
    refused = client.post(f"{URL}/estimate-from-hardness", json={"shore_a": 95})
    assert refused.status_code == 422
    assert refused.json()["errors"] == [
        {"field": "body.shore_a", "message": "Enter a Shore A hardness from 30 to 90."}
    ]


@pytest.mark.parametrize(
    ("error", "status"),
    [(SetupNotFound("x"), 404), (PartNotFound("x"), 404), (MaterialUnknown("x"), 422)],
)
def test_req_si_045_046_assignment_errors_become_problem_details(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, error: Exception, status: int
) -> None:
    monkeypatch.setattr(setup_service, "assign_material", _raises(error))
    monkeypatch.setattr(setup_service, "remove_material", _raises(error))
    url = f"/api/v1/setups/{uuid.uuid4()}/parts/{uuid.uuid4()}/material"

    assigned = client.put(url, json={"material_id": str(STEEL_ID)})
    assert assigned.status_code == status
    assert assigned.headers["content-type"].startswith(PROBLEM)
    if status == 422:
        assert [e["field"] for e in assigned.json()["errors"]] == ["body.material_id"]
    else:
        assert client.delete(url).status_code == 404


def test_req_si_036_two_copies_at_the_same_time_give_a_conflict_not_a_500(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The unique index refuses the second of two copies that chose the same name.
    error = MaterialNameTaken("Another material already has this name.")
    monkeypatch.setattr(service, "copy_material", _raises(error))
    response = client.post(f"{URL}/{STEEL_ID}/copy")
    assert response.status_code == 409
    assert response.headers["content-type"].startswith(PROBLEM)
    assert response.json()["detail"] == str(error)
