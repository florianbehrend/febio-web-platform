"""US1 generated OpenAPI vs the spec 004 design contract (REQ-AU-013, REQ-AU-064)."""

from typing import Any

import pytest
import yaml

from tests.conftest import REPO_ROOT, openapi_schema

DESIGN_PATH = REPO_ROOT / "specs/004-user-auth/contracts/openapi.yaml"

#: Fields that must never appear in a response schema (REQ-AU-064).
FORBIDDEN_FIELDS = {"password", "password_hash", "secret", "token", "token_hash"}


@pytest.fixture(scope="module")
def design() -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(DESIGN_PATH.read_text(encoding="utf-8"))
    return data


@pytest.fixture(scope="module")
def generated() -> dict[str, Any]:
    return openapi_schema()


def test_req_au_013_sign_in_matches_design(
    design: dict[str, Any], generated: dict[str, Any]
) -> None:
    designed = design["paths"]["/api/v1/auth/session"]["post"]
    operation = generated["paths"]["/api/v1/auth/session"]["post"]
    assert operation["operationId"] == designed["operationId"] == "signIn"
    assert operation["security"] == designed["security"] == []
    assert set(designed["responses"]) == {"200", "401", "403", "422", "429", "503"}
    assert set(designed["responses"]) <= set(operation["responses"])
    body = operation["requestBody"]["content"]["application/json"]["schema"]
    assert body == {"$ref": "#/components/schemas/SignInRequest"}


@pytest.mark.parametrize(
    ("path", "method", "operation_id"),
    [
        ("/api/v1/auth/session", "get", "getSession"),
        ("/api/v1/auth/session", "delete", "signOut"),
        ("/api/v1/auth/password", "post", "changePassword"),
    ],
)
def test_req_au_013_get_session_sign_out_and_change_password_match_design(
    design: dict[str, Any], generated: dict[str, Any], path: str, method: str, operation_id: str
) -> None:
    designed = design["paths"][path][method]
    operation = generated["paths"][path][method]
    assert operation["operationId"] == designed["operationId"] == operation_id
    assert operation["security"] == designed["security"] == [{"sessionCookie": []}]
    assert set(designed["responses"]) <= set(operation["responses"])


@pytest.mark.parametrize(
    ("path", "method"), [("/api/v1/auth/session", "post"), ("/api/v1/auth/password", "post")]
)
def test_req_au_040_429_documents_retry_after_header(
    design: dict[str, Any], generated: dict[str, Any], path: str, method: str
) -> None:
    designed = design["paths"][path][method]["responses"]["429"]["headers"]["Retry-After"]
    header = generated["paths"][path][method]["responses"]["429"]["headers"]["Retry-After"]
    assert header["schema"] == designed["schema"] == {"type": "integer", "minimum": 1}


def _assert_password_field(field: dict[str, Any]) -> None:
    assert field["format"] == "password"
    assert field["writeOnly"] is True
    assert (field["minLength"], field["maxLength"]) == (1, 1024)


@pytest.mark.parametrize(
    "name", ["SignInRequest", "ChangePasswordRequest", "AccountView", "SessionView"]
)
def test_req_au_013_schemas_have_designed_properties(
    design: dict[str, Any], generated: dict[str, Any], name: str
) -> None:
    designed = design["components"]["schemas"][name]
    schema = generated["components"]["schemas"][name]
    assert set(designed["properties"]) == set(schema["properties"])
    assert set(designed["required"]) == set(schema["required"])
    if name == "SignInRequest":
        assert schema["additionalProperties"] is False
        _assert_password_field(schema["properties"]["password"])
        sign_in_name = schema["properties"]["sign_in_name"]
        assert (sign_in_name["minLength"], sign_in_name["maxLength"]) == (1, 254)
    if name == "ChangePasswordRequest":
        assert schema["additionalProperties"] is False
        _assert_password_field(schema["properties"]["current_password"])
        _assert_password_field(schema["properties"]["new_password"])


def _referenced_schemas(node: object, schemas: dict[str, Any], seen: set[str]) -> None:
    if isinstance(node, dict):
        ref = node.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/components/schemas/"):
            name = ref.rsplit("/", 1)[1]
            if name not in seen:
                seen.add(name)
                _referenced_schemas(schemas[name], schemas, seen)
        for value in node.values():
            _referenced_schemas(value, schemas, seen)
    elif isinstance(node, list):
        for value in node:
            _referenced_schemas(value, schemas, seen)


def test_req_au_064_no_response_schema_has_password_or_secret_field(
    generated: dict[str, Any],
) -> None:
    schemas = generated["components"]["schemas"]
    seen: set[str] = set()
    for item in generated["paths"].values():
        for operation in item.values():
            _referenced_schemas(operation.get("responses", {}), schemas, seen)
    assert "SessionView" in seen
    for name in seen:
        fields = set(schemas[name].get("properties", {}))
        assert not fields & FORBIDDEN_FIELDS, f"{name} exposes {fields & FORBIDDEN_FIELDS}"
