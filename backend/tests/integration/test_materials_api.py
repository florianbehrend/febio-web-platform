"""US2 material library through the API (REQ-SI-030 to REQ-SI-043)."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

from febio_platform.materials import RUBBER_50_SHORE_A_ID, STEEL_ID

pytestmark = pytest.mark.integration

PROBLEM = "application/problem+json"
URL = "/api/v1/materials"

NEO_HOOKE: dict[str, Any] = {
    "name": "NBR 70",
    "model": "neo_hooke",
    "density_kg_m3": 1250,
    "parameters": {"c10_mpa": 0.92, "bulk_modulus_mpa": 183.0},
}
LINEAR: dict[str, Any] = {
    "name": "Aluminium",
    "model": "linear_elastic",
    "density_kg_m3": 2700,
    "parameters": {"youngs_modulus_mpa": 70000, "poissons_ratio": 0.33},
}
MOONEY: dict[str, Any] = {
    "name": "EPDM, two terms",
    "model": "mooney_rivlin",
    "density_kg_m3": 1150,
    "parameters": {"c10_mpa": 0.3, "c01_mpa": 0.08, "bulk_modulus_mpa": 76.0},
}
YEOH: dict[str, Any] = {
    "name": "Rubber, three terms",
    "model": "yeoh",
    "density_kg_m3": 1400,
    "parameters": {
        "c10_mpa": 0.3901,
        "c20_mpa": -0.0048,
        "c30_mpa": 0.0015,
        "bulk_modulus_mpa": 2000.0,
    },
}


def create(api: TestClient, body: dict[str, Any]) -> dict[str, Any]:
    response = api.post(URL, json=body)
    assert response.status_code == 201, response.text
    created: dict[str, Any] = response.json()
    return created


def fields(response: Any) -> list[str]:
    assert response.status_code == 422, response.text
    assert response.headers["content-type"].startswith(PROBLEM)
    return sorted(error["field"] for error in response.json()["errors"])


def test_req_si_031_032_the_library_starts_with_steel_and_rubber(api: TestClient) -> None:
    listed = api.get(URL).json()
    assert [m["name"] for m in listed] == ["Rubber 50 Shore A", "Steel"]
    rubber, steel = listed
    assert steel == {
        "material_id": str(STEEL_ID),
        "name": "Steel",
        "model": "linear_elastic",
        "density_kg_m3": 7850,
        "parameters": {"youngs_modulus_mpa": 210000, "poissons_ratio": 0.3},
        "predefined": True,
        "estimated_from_shore_a": None,
        "version": 1,
        "created_at": steel["created_at"],
        "updated_at": steel["updated_at"],
        "last_changed_by": None,  # spec 011: nobody changed it (REQ-GR-050)
        "last_changed_by_me": False,
        "last_changed_at": steel["last_changed_at"],
        "owner_display_name": None,  # predefined materials have no owner (REQ-OW-005)
        "owner_is_active": None,  # REQ-AD-036
        "may_change": False,
        "warnings": [],
    }
    assert rubber["material_id"] == str(RUBBER_50_SHORE_A_ID)
    assert (rubber["model"], rubber["density_kg_m3"], rubber["predefined"]) == (
        "neo_hooke",
        1400,
        True,
    )
    assert rubber["estimated_from_shore_a"] == 50

    estimate = api.post(f"{URL}/estimate-from-hardness", json={"shore_a": 50}).json()
    assert rubber["parameters"] == {
        "c10_mpa": estimate["c10_mpa"],
        "bulk_modulus_mpa": estimate["bulk_modulus_mpa"],
    }


def test_req_si_030_predefined_materials_come_first_then_by_name(api: TestClient) -> None:
    for name in ("zinc", "Aluminium", "brass"):
        create(api, {**LINEAR, "name": name})
    assert [m["name"] for m in api.get(URL).json()] == [
        "Rubber 50 Shore A",
        "Steel",
        "Aluminium",
        "brass",
        "zinc",
    ]


@pytest.mark.parametrize("body", [LINEAR, NEO_HOOKE, MOONEY, YEOH], ids=lambda body: body["model"])
def test_req_si_033_create_a_material_of_each_model(api: TestClient, body: dict[str, Any]) -> None:
    created = create(api, {**body, "name": f"  {body['name']}  "})
    assert created == {
        **body,
        "material_id": created["material_id"],
        "predefined": False,
        "estimated_from_shore_a": None,
        "version": 1,
        "created_at": created["created_at"],
        "updated_at": created["updated_at"],
        "last_changed_by": "Anna Example",
        "last_changed_by_me": True,
        "last_changed_at": created["last_changed_at"],
        "owner_display_name": "Anna Example",  # REQ-OW-001
        "owner_is_active": True,  # REQ-AD-036
        "may_change": True,
        "warnings": [],  # REQ-SI-108: also none for the reference Yeoh values
    }
    read = api.get(f"{URL}/{created['material_id']}")
    assert read.status_code == 200
    assert read.json() == created
    assert created in api.get(URL).json()


def test_req_si_108_yeoh_values_worth_a_second_look_are_saved_with_warnings(
    api: TestClient,
) -> None:
    """The example of issue 116: no stiffness at larger strains, and a D1 typed in as K."""
    parameters = {"c10_mpa": 0.39, "c20_mpa": -5.0, "c30_mpa": -5.0, "bulk_modulus_mpa": 0.001}
    created = create(api, {**YEOH, "parameters": parameters})
    assert created["parameters"] == parameters
    stiffness, bulk = created["warnings"]
    assert "loses its stiffness" in stiffness
    assert "bulk modulus" in bulk and "K = 2 / D1" in bulk
    assert api.get(f"{URL}/{created['material_id']}").json()["warnings"] == [stiffness, bulk]
    [listed] = [m for m in api.get(URL).json() if m["material_id"] == created["material_id"]]
    assert listed["warnings"] == [stiffness, bulk]

    # Correcting the values removes the warnings; a copy carries those of its values.
    copy = api.post(f"{URL}/{created['material_id']}/copy").json()
    assert copy["warnings"] == [stiffness, bulk]
    updated = api.put(f"{URL}/{created['material_id']}", json=YEOH)
    assert updated.status_code == 200
    assert updated.json()["warnings"] == []


def test_req_si_108_the_predefined_materials_have_no_warnings(api: TestClient) -> None:
    assert [m["warnings"] for m in api.get(URL).json() if m["predefined"]] == [[], []]


def test_req_si_034_invalid_values_are_refused_with_every_field(api: TestClient) -> None:
    body = {
        "name": "",
        "model": "mooney_rivlin",
        "density_kg_m3": 0,
        "parameters": {"c10_mpa": -1, "c01_mpa": "soft", "shear": 1},
    }
    assert fields(api.post(URL, json=body)) == [
        "body.density_kg_m3",
        "body.name",
        "body.parameters.bulk_modulus_mpa",
        "body.parameters.c01_mpa",
        "body.parameters.c10_mpa",
        "body.parameters.shear",
    ]
    existing = create(api, NEO_HOOKE)["material_id"]
    assert fields(api.put(f"{URL}/{existing}", json={**NEO_HOOKE, "parameters": {}})) == [
        "body.parameters.bulk_modulus_mpa",
        "body.parameters.c10_mpa",
    ]
    assert [m["name"] for m in api.get(URL).json()] == ["Rubber 50 Shore A", "Steel", "NBR 70"]


@pytest.mark.parametrize("name", ["NBR 70", "nbr 70", "  NBR 70 ", "STEEL"])
def test_req_si_035_a_name_in_use_is_refused_in_any_letter_case(api: TestClient, name: str) -> None:
    create(api, NEO_HOOKE)
    other = create(api, LINEAR)
    for response in (
        api.post(URL, json={**MOONEY, "name": name}),
        api.put(f"{URL}/{other['material_id']}", json={**LINEAR, "name": name}),
    ):
        assert response.status_code == 409
        assert response.headers["content-type"].startswith(PROBLEM)
        assert "name" in response.json()["detail"]
    assert api.get(f"{URL}/{other['material_id']}").json() == other


def test_req_si_036_update_replaces_the_values_and_raises_the_version(api: TestClient) -> None:
    created = create(api, {**NEO_HOOKE, "estimated_from_shore_a": 70})
    url = f"{URL}/{created['material_id']}"

    renamed = api.put(url, json={**NEO_HOOKE, "name": "nbr 70"})  # its own name, other case
    assert renamed.status_code == 200
    assert (renamed.json()["name"], renamed.json()["version"]) == ("nbr 70", 2)
    assert renamed.json()["estimated_from_shore_a"] is None  # a replacement, not a patch

    changed = api.put(url, json=MOONEY)
    assert changed.status_code == 200
    body = changed.json()
    assert body == {
        **MOONEY,
        "material_id": created["material_id"],
        "predefined": False,
        "estimated_from_shore_a": None,
        "version": 3,
        "created_at": created["created_at"],
        "updated_at": body["updated_at"],
        "last_changed_by": "Anna Example",
        "last_changed_by_me": True,
        "last_changed_at": body["last_changed_at"],
        "owner_display_name": "Anna Example",
        "owner_is_active": True,  # REQ-AD-036
        "may_change": True,
        "warnings": [],
    }
    assert body["updated_at"] > created["updated_at"]
    assert api.get(url).json() == body


def test_req_si_036_delete_removes_the_material(api: TestClient) -> None:
    created = create(api, NEO_HOOKE)
    url = f"{URL}/{created['material_id']}"
    assert api.delete(url).status_code == 204
    assert api.get(url).status_code == 404
    assert api.delete(url).status_code == 404
    assert [m["name"] for m in api.get(URL).json()] == ["Rubber 50 Shore A", "Steel"]
    create(api, NEO_HOOKE)  # the name is free again


def test_req_si_036_copy_gives_an_editable_material_with_a_new_name(api: TestClient) -> None:
    first = api.post(f"{URL}/{STEEL_ID}/copy")
    assert first.status_code == 201
    copy = first.json()
    steel = api.get(f"{URL}/{STEEL_ID}").json()
    assert copy == {
        **steel,
        "material_id": copy["material_id"],
        "name": "Steel copy",
        "predefined": False,
        "version": 1,
        "created_at": copy["created_at"],
        "updated_at": copy["updated_at"],
        "last_changed_by": "Anna Example",
        "last_changed_by_me": True,
        "last_changed_at": copy["last_changed_at"],
        "owner_display_name": "Anna Example",  # the copy belongs to the copier (REQ-OW-003)
        "owner_is_active": True,  # REQ-AD-036
        "may_change": True,
        "warnings": [],
    }
    assert copy["material_id"] != str(STEEL_ID)

    second = api.post(f"{URL}/{STEEL_ID}/copy").json()
    third = api.post(f"{URL}/{STEEL_ID}/copy").json()
    assert (second["name"], third["name"]) == ("Steel copy 2", "Steel copy 3")

    edited = api.put(f"{URL}/{copy['material_id']}", json={**LINEAR, "name": "Steel, soft"})
    assert edited.status_code == 200

    rubber_copy = api.post(f"{URL}/{RUBBER_50_SHORE_A_ID}/copy").json()
    assert rubber_copy["estimated_from_shore_a"] == 50  # the origin of the values is kept


def test_req_si_036_the_name_of_a_copy_never_exceeds_100_characters(api: TestClient) -> None:
    long = create(api, {**LINEAR, "name": "x" * 100})
    names = [api.post(f"{URL}/{long['material_id']}/copy").json()["name"] for _ in range(2)]
    assert names == ["x" * 95 + " copy", "x" * 93 + " copy 2"]


def test_req_si_037_predefined_materials_cannot_be_changed_or_deleted(api: TestClient) -> None:
    before = api.get(URL).json()
    for material_id in (STEEL_ID, RUBBER_50_SHORE_A_ID):
        for response in (
            api.put(f"{URL}/{material_id}", json=LINEAR),
            api.delete(f"{URL}/{material_id}"),
        ):
            assert response.status_code == 403
            assert response.headers["content-type"].startswith(PROBLEM)
            assert "copy" in response.json()["detail"]
    assert api.get(URL).json() == before


def test_req_si_041_the_estimate_for_50_shore_a(api: TestClient) -> None:
    response = api.post(f"{URL}/estimate-from-hardness", json={"shore_a": 50})
    assert response.status_code == 200
    assert response.json() == {
        "shore_a": 50,
        "youngs_modulus_mpa": 2.46,
        "c10_mpa": 0.409,
        "bulk_modulus_mpa": 81.6,
    }
    assert [m["name"] for m in api.get(URL).json()] == [
        "Rubber 50 Shore A",
        "Steel",
    ]  # nothing stored


@pytest.mark.parametrize("hardness", [20, 29.9, 90.1, "hard", None])
def test_req_si_042_a_hardness_outside_the_range_is_refused_with_the_range(
    api: TestClient, hardness: object
) -> None:
    response = api.post(f"{URL}/estimate-from-hardness", json={"shore_a": hardness})
    assert fields(response) == ["body.shore_a"]
    assert "30 to 90" in response.json()["errors"][0]["message"]


def test_req_si_043_the_hardness_is_stored_with_the_material(api: TestClient) -> None:
    estimate = api.post(f"{URL}/estimate-from-hardness", json={"shore_a": 70}).json()
    created = create(
        api,
        {
            **NEO_HOOKE,
            "parameters": {
                "c10_mpa": estimate["c10_mpa"],
                "bulk_modulus_mpa": estimate["bulk_modulus_mpa"],
            },
            "estimated_from_shore_a": 70,
        },
    )
    assert created["estimated_from_shore_a"] == 70
    assert api.get(f"{URL}/{created['material_id']}").json()["estimated_from_shore_a"] == 70
    assert fields(api.post(URL, json={**LINEAR, "name": "Al", "estimated_from_shore_a": 70})) == [
        "body.estimated_from_shore_a"
    ]


def test_unknown_material_ids_are_not_found(api: TestClient) -> None:
    unknown = uuid.uuid4()
    for response in (
        api.get(f"{URL}/{unknown}"),
        api.put(f"{URL}/{unknown}", json=LINEAR),
        api.delete(f"{URL}/{unknown}"),
        api.post(f"{URL}/{unknown}/copy"),
    ):
        assert response.status_code == 404
        assert response.headers["content-type"].startswith(PROBLEM)
    assert api.get(f"{URL}/not-a-uuid").status_code == 422


def test_req_au_011_the_library_needs_a_session(api: TestClient) -> None:
    api.cookies.clear()
    assert api.get(URL).status_code == 401
    assert api.post(f"{URL}/estimate-from-hardness", json={"shore_a": 50}).status_code == 401


def test_req_si_036_changes_are_logged(
    api: TestClient, log_capture: list[dict[str, object]]
) -> None:
    created = create(api, NEO_HOOKE)
    material_id = created["material_id"]
    api.put(f"{URL}/{material_id}", json=MOONEY)
    copy_id = api.post(f"{URL}/{material_id}/copy").json()["material_id"]
    api.delete(f"{URL}/{material_id}")
    events = [
        (entry["change"], entry["material_id"])
        for entry in log_capture
        if entry.get("event") == "material_changed"
    ]
    assert events == [
        ("created", material_id),
        ("updated", material_id),
        ("copied", copy_id),
        ("deleted", material_id),
    ]
