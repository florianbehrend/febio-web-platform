"""US3 generated OpenAPI vs the design contract (REQ-BF-001, REQ-BF-002, SC-002)."""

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
