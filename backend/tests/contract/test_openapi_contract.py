"""Generated OpenAPI vs the design contracts (REQ-BF-001, REQ-BF-002, SC-002; REQ-SI-090).

Spec 001's contract is checked in full. Spec 003's contract is enabled operation by
operation and schema by schema, as its user stories are implemented.
"""

from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient

from febio_platform.app.main import create_app
from tests.conftest import REPO_ROOT, make_settings

DESIGN_PATH = REPO_ROOT / "specs/001-backend-foundation/contracts/openapi.yaml"

#: Design schema name -> generated schema name
SCHEMA_NAMES = {
    "Job": "JobView",
    "HealthReport": "HealthReport",
    "Problem": "Problem",
    "ValidationProblem": "ValidationProblem",
    "DummyJobParams": "DummyJobParams",
}


@pytest.fixture(scope="module")
def design() -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(DESIGN_PATH.read_text())
    return data


@pytest.fixture(scope="module")
def generated() -> dict[str, Any]:
    schema: dict[str, Any] = create_app(make_settings()).openapi()
    return schema


def test_req_bf_001_is_openapi_3_1(generated: dict[str, Any]) -> None:
    assert generated["openapi"].startswith("3.1")


def test_req_bf_001_every_designed_operation_exists(
    design: dict[str, Any], generated: dict[str, Any]
) -> None:
    for path, operations in design["paths"].items():
        assert path in generated["paths"], f"missing path {path}"
        for method, operation in operations.items():
            gen_op = generated["paths"][path].get(method)
            assert gen_op is not None, f"missing {method.upper()} {path}"
            assert gen_op["operationId"] == operation["operationId"]
            for status in operation["responses"]:
                assert str(status) in gen_op["responses"], f"{method} {path} lacks {status}"


@pytest.mark.parametrize("design_name", sorted(SCHEMA_NAMES))
def test_req_bf_001_schemas_have_designed_properties(
    design: dict[str, Any], generated: dict[str, Any], design_name: str
) -> None:
    designed = design["components"]["schemas"][design_name]
    if "allOf" in designed:  # ValidationProblem = Problem + errors
        props = set(design["components"]["schemas"]["Problem"]["properties"])
        for part in designed["allOf"]:
            props |= set(part.get("properties", {}))
    else:
        props = set(designed["properties"])
    gen = generated["components"]["schemas"][SCHEMA_NAMES[design_name]]
    assert props <= set(gen["properties"]), props - set(gen["properties"])


def test_req_bf_002_docs_page_is_served() -> None:
    client = TestClient(create_app(make_settings()))
    response = client.get("/api/docs")
    assert response.status_code == 200
    assert "swagger" in response.text.lower()
    assert client.get("/api/v1/openapi.json").status_code == 200


# --------------------------------------------------------------------------- spec 003

SI_DESIGN_PATH = REPO_ROOT / "specs/003-simulation-input-setup/contracts/openapi.yaml"

#: Every operation of spec 003 (user stories 1 to 6); see the test below that none is left out.
SI_OPERATIONS = {
    "listSetups",
    "createSetup",
    "getSetup",
    "renameSetup",
    "deleteSetup",
    "uploadSetupGeometry",
    "getGeometryPreview",
    "updatePart",
    # user story 2: the tag "materials" and the two material operations of a part
    "listMaterials",
    "createMaterial",
    "getMaterial",
    "updateMaterial",
    "deleteMaterial",
    "copyMaterial",
    "estimateNeoHookeFromHardness",
    "assignPartMaterial",
    "removePartMaterial",
    # user story 3: fixation, movement and force of a part
    "setPartFixation",
    "removePartFixation",
    "setPartMovement",
    "removePartMovement",
    "setPartForce",
    "removePartForce",
    # user story 4: the tag "contacts"
    "createContact",
    "updateContact",
    "deleteContact",
    # user story 5: readiness and duplicate
    "getSetupReadiness",
    "duplicateSetup",
    # dismissing a failed upload (REQ-SI-105, REQ-SI-106)
    "dismissGeometryImport",
}

#: Design schema name -> generated schema name, for the schemas that exist so far.
SI_SCHEMA_NAMES = {
    "SetupNameInput": "SetupNameInput",
    "SetupSummary": "SetupSummary",
    "SetupDetail": "SetupDetail",
    "GeometryInfo": "GeometryInfo",
    "GeometryImport": "GeometryImport",
    "Part": "PartView",
    "ReadinessReport": "ReadinessReport",
    "MaterialInput": "MaterialInput",
    "Material": "MaterialView",
    "MaterialAssignment": "MaterialAssignment",
    "Fixation": "Fixation",
    "Movement": "Movement",
    "Force": "Force",
    "Contact": "ContactView",
}

_METHODS = {"get", "post", "put", "patch", "delete"}


@pytest.fixture(scope="module")
def si_design() -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(SI_DESIGN_PATH.read_text())
    return data


def _designed_operations(design: dict[str, Any]) -> dict[str, tuple[str, str, dict[str, Any]]]:
    return {
        operation["operationId"]: (path, method, operation)
        for path, item in design["paths"].items()
        for method, operation in item.items()
        if method in _METHODS
    }


def test_req_si_090_enabled_operations_are_in_the_design(si_design: dict[str, Any]) -> None:
    assert SI_OPERATIONS <= set(_designed_operations(si_design))


def test_req_si_090_no_designed_operation_is_left_out(si_design: dict[str, Any]) -> None:
    """Every path of contracts/openapi.yaml is checked against the generated description."""
    assert set(_designed_operations(si_design)) == SI_OPERATIONS


def test_req_si_071_a_part_update_takes_a_name_and_a_mesh_size(
    si_design: dict[str, Any], generated: dict[str, Any]
) -> None:
    path = "/api/v1/setups/{setup_id}/parts/{part_id}"
    designed = si_design["paths"][path]["patch"]["requestBody"]["content"]["application/json"]
    gen = generated["components"]["schemas"]["PartUpdate"]
    assert set(designed["schema"]["properties"]) == set(gen["properties"])
    assert gen["additionalProperties"] is False


def test_req_si_006_the_name_of_a_copy_is_optional(generated: dict[str, Any]) -> None:
    operation = generated["paths"]["/api/v1/setups/{setup_id}/duplicate"]["post"]
    assert operation["requestBody"].get("required", False) is False
    assert {"201", "404", "409", "422"} <= set(operation["responses"])
    assert "name" not in generated["components"]["schemas"]["SetupDuplicateInput"].get(
        "required", []
    )


@pytest.mark.parametrize("operation_id", sorted(SI_OPERATIONS))
def test_req_si_090_designed_operation_exists(
    si_design: dict[str, Any], generated: dict[str, Any], operation_id: str
) -> None:
    path, method, operation = _designed_operations(si_design)[operation_id]
    gen_op = generated["paths"].get(path, {}).get(method)
    assert gen_op is not None, f"missing {method.upper()} {path}"
    assert gen_op["operationId"] == operation_id
    assert gen_op["tags"] == operation["tags"]
    for status in operation["responses"]:
        assert str(status) in gen_op["responses"], f"{method} {path} lacks {status}"


def test_req_si_090_upload_takes_a_multipart_file_and_the_replace_flag(
    generated: dict[str, Any],
) -> None:
    operation = generated["paths"]["/api/v1/setups/{setup_id}/geometry"]["post"]
    assert "multipart/form-data" in operation["requestBody"]["content"]
    assert {p["name"] for p in operation["parameters"]} == {"setup_id", "replace", "If-Match"}
    preview = generated["paths"]["/api/v1/geometries/{geometry_id}/preview"]["get"]
    assert "model/gltf-binary" in preview["responses"]["200"]["content"]


@pytest.mark.parametrize("design_name", sorted(SI_SCHEMA_NAMES))
def test_req_si_090_schemas_have_designed_properties(
    si_design: dict[str, Any], generated: dict[str, Any], design_name: str
) -> None:
    props = set(si_design["components"]["schemas"][design_name]["properties"])
    gen = generated["components"]["schemas"][SI_SCHEMA_NAMES[design_name]]
    assert props <= set(gen["properties"]), props - set(gen["properties"])


def test_req_si_092_validation_errors_list_each_field(generated: dict[str, Any]) -> None:
    for path, method in (("/api/v1/setups", "post"), ("/api/v1/setups/{setup_id}", "patch")):
        response = generated["paths"][path][method]["responses"]["422"]
        schema = response["content"]["application/problem+json"]["schema"]
        if "$ref" in schema:
            schema = generated["components"]["schemas"][schema["$ref"].rsplit("/", 1)[-1]]
        assert "errors" in schema["properties"]


def test_req_si_090_every_operation_tagged_materials_is_enabled(si_design: dict[str, Any]) -> None:
    tagged = {
        operation_id
        for operation_id, (_, _, operation) in _designed_operations(si_design).items()
        if "materials" in operation["tags"]
    }
    assert tagged and tagged <= SI_OPERATIONS


def test_req_si_033_material_parameters_are_one_of_the_designed_sets(
    si_design: dict[str, Any], generated: dict[str, Any]
) -> None:
    designed = {
        option["title"]: option
        for option in si_design["components"]["schemas"]["MaterialParameters"]["oneOf"]
    }
    assert set(designed) == {
        "LinearElasticParameters",
        "NeoHookeParameters",
        "MooneyRivlinParameters",
        "YeohParameters",  # REQ-SI-044
    }
    schemas = generated["components"]["schemas"]
    for name, option in designed.items():
        assert set(schemas[name]["properties"]) == set(option["properties"])
        assert set(schemas[name]["required"]) == set(option["required"])
        assert schemas[name]["additionalProperties"] is False
    for owner in ("MaterialInput", "MaterialView", "MaterialAssignment"):
        options = schemas[owner]["properties"]["parameters"]["anyOf"]
        assert {option["$ref"].rsplit("/", 1)[-1] for option in options} == set(designed)
    assert set(schemas["MaterialModel"]["enum"]) == set(
        si_design["components"]["schemas"]["MaterialModel"]["enum"]
    )


def test_req_si_108_a_library_material_carries_its_warnings(
    si_design: dict[str, Any], generated: dict[str, Any]
) -> None:
    designed = si_design["components"]["schemas"]["Material"]["properties"]["warnings"]
    built = generated["components"]["schemas"]["MaterialView"]
    assert designed["type"] == built["properties"]["warnings"]["type"] == "array"
    assert designed["items"] == built["properties"]["warnings"]["items"] == {"type": "string"}
    assert "warnings" in built["required"]


def test_req_si_089_the_finding_codes_are_the_designed_ones(
    si_design: dict[str, Any], generated: dict[str, Any]
) -> None:
    report = si_design["components"]["schemas"]["ReadinessReport"]
    designed = report["properties"]["findings"]["items"]["properties"]["code"]["enum"]
    assert "material_warning" in designed
    assert generated["components"]["schemas"]["FindingCode"]["enum"] == designed


def test_req_si_047_a_part_carries_its_material_or_null(generated: dict[str, Any]) -> None:
    material = generated["components"]["schemas"]["PartView"]["properties"]["material"]
    options = material["anyOf"]
    assert {"$ref": "#/components/schemas/MaterialAssignment"} in options
    assert {"type": "null"} in options


def test_req_si_090_every_operation_tagged_contacts_is_enabled(si_design: dict[str, Any]) -> None:
    tagged = {
        operation_id
        for operation_id, (_, _, operation) in _designed_operations(si_design).items()
        if "contacts" in operation["tags"]
    }
    assert tagged and tagged <= SI_OPERATIONS


@pytest.mark.parametrize("kind", ["fixation", "movement", "force"])
def test_req_si_056_a_part_carries_its_loads_or_null(generated: dict[str, Any], kind: str) -> None:
    options = generated["components"]["schemas"]["PartView"]["properties"][kind]["anyOf"]
    assert {"$ref": f"#/components/schemas/{kind.capitalize()}"} in options
    assert {"type": "null"} in options


def test_req_si_060_contact_bodies_are_as_designed(
    si_design: dict[str, Any], generated: dict[str, Any]
) -> None:
    schemas = generated["components"]["schemas"]
    for operation_id, name in (
        ("createContact", "ContactInput"),
        ("updateContact", "ContactUpdate"),
    ):
        path, method, operation = _designed_operations(si_design)[operation_id]
        designed = operation["requestBody"]["content"]["application/json"]["schema"]
        body = generated["paths"][path][method]["requestBody"]["content"]["application/json"]
        assert body["schema"] == {"$ref": f"#/components/schemas/{name}"}
        assert set(schemas[name]["properties"]) == set(designed["properties"])
        assert set(schemas[name]["required"]) == set(designed["required"])
        assert schemas[name]["additionalProperties"] is False
        assert schemas[name]["properties"]["friction_coefficient"]["minimum"] == 0
    contacts = schemas["SetupDetail"]["properties"]["contacts"]
    assert contacts["items"] == {"$ref": "#/components/schemas/ContactView"}


def test_req_si_008_the_duplicate_conflict_says_why_in_the_description(
    generated: dict[str, Any],
) -> None:
    """The 409 keeps its own text and the Problem schema (review of pull request 37)."""
    conflict = generated["paths"]["/api/v1/setups/{setup_id}/duplicate"]["post"]["responses"]["409"]
    assert "still being processed" in conflict["description"]
    assert conflict["content"]["application/problem+json"]["schema"] == {
        "$ref": "#/components/schemas/Problem"
    }
