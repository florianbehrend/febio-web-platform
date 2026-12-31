"""Every operation under ``/api/v1/admin`` is checked (spec 013, REQ-AD-091, REQ-AD-007,
REQ-AD-066).

No database: the generated OpenAPI description and the routes of the app are compared with
``tests/administration_requests.py``. ``tests/integration/test_administration_refused.py`` then
proves that each operation refuses a user who is not an administrator (REQ-AD-090).
"""

from typing import Any

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute, iter_route_contexts

from febio_platform import identity
from febio_platform.app.main import create_app
from tests.administration_requests import ADMIN_PREFIX, ADMIN_REQUESTS
from tests.conftest import make_settings

#: Response properties that name a password but carry none (REQ-AD-010, REQ-AD-023).
NOT_PASSWORD_DATA = {"must_change_password", "temporary_password_expires_at"}


def admin_operations(schema: dict[str, Any]) -> dict[str, tuple[str, str, dict[str, Any]]]:
    """Every operation under the administration part of the API, of any method."""
    return {
        operation["operationId"]: (method.upper(), path, operation)
        for path, item in schema["paths"].items()
        if path.startswith(ADMIN_PREFIX)
        for method, operation in item.items()
        if method in {"get", "post", "put", "patch", "delete"}
    }


def unlisted(schema: dict[str, Any]) -> list[str]:
    return sorted(set(admin_operations(schema)) - ADMIN_REQUESTS.keys())


def _uses(dependant: Dependant, call: object) -> bool:
    return any(dep.call is call or _uses(dep, call) for dep in dependant.dependencies)


def without_role_check(app: FastAPI) -> list[str]:
    """The operation ids under ``/admin`` that do not depend on ``require_administrator``."""
    return sorted(
        str(route.operation_id)
        for route in iter_route_contexts(app.routes)
        if isinstance(route.original_route, APIRoute)
        and route.path.startswith(ADMIN_PREFIX)
        and not _uses(route.dependant, identity.require_administrator)
    )


@pytest.fixture(scope="module")
def app() -> FastAPI:
    return create_app(make_settings())


@pytest.fixture(scope="module")
def generated(app: FastAPI) -> dict[str, Any]:
    schema: dict[str, Any] = app.openapi()
    return schema


def test_req_ad_091_every_admin_operation_is_in_the_request_table(
    generated: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    missing = unlisted(generated)
    assert not missing, (
        "These operations are under /api/v1/admin but have no entry in ADMIN_REQUESTS "
        f"(tests/administration_requests.py): {', '.join(missing)}"
    )
    operations = admin_operations(generated)
    assert operations, "the administration router is not included"
    for operation_id, request in ADMIN_REQUESTS.items():
        assert operation_id in operations, f"stale entry {operation_id}"
        method, path, _ = operations[operation_id]
        assert (request.method, request.path) == (method, path), operation_id
    with capsys.disabled():
        print(f"\nREQ-AD-091: administration operations checked: {len(ADMIN_REQUESTS)}")


def test_req_ad_091_an_unlisted_operation_fails_the_check() -> None:
    app = create_app(make_settings())
    forgotten = APIRouter(prefix=ADMIN_PREFIX)

    @forgotten.post("/forgotten", operation_id="adminForgotten")
    def forgotten_operation() -> None:
        return None

    identity.include_protected(app, forgotten)
    app.openapi_schema = None

    assert unlisted(app.openapi()) == ["adminForgotten"]
    assert without_role_check(app) == ["adminForgotten"]


def test_req_ad_007_every_admin_operation_requires_the_administrator_dependency(
    app: FastAPI, generated: dict[str, Any]
) -> None:
    assert without_role_check(app) == []
    for operation_id, (_, _, operation) in admin_operations(generated).items():
        assert "403" in operation["responses"], f"{operation_id} does not document 403"


def test_req_ad_015_administration_adds_no_public_operation(generated: dict[str, Any]) -> None:
    """Users still cannot create accounts themselves (REQ-AU-055)."""
    assert identity.PUBLIC_OPERATION_IDS == {"getHealth", "signIn"}
    for operation_id, (_, _, operation) in admin_operations(generated).items():
        assert operation.get("security") != [], operation_id


def _properties(schema: dict[str, Any], components: dict[str, Any], seen: set[str]) -> set[str]:
    """All property names reachable from a schema, following references."""
    names: set[str] = set()
    ref = schema.get("$ref")
    if isinstance(ref, str):
        name = ref.rsplit("/", 1)[-1]
        if name in seen:
            return names
        seen.add(name)
        return _properties(components[name], components, seen)
    for key, value in schema.get("properties", {}).items():
        names.add(key)
        names |= _properties(value, components, seen)
    for key in ("items", "additionalProperties"):
        if isinstance(schema.get(key), dict):
            names |= _properties(schema[key], components, seen)
    for key in ("anyOf", "oneOf", "allOf"):
        for option in schema.get(key, []):
            names |= _properties(option, components, seen)
    return names


def test_req_ad_066_no_password_field_in_any_response_schema(
    generated: dict[str, Any],
) -> None:
    components = generated["components"]["schemas"]
    for item in generated["paths"].values():
        for method, operation in item.items():
            if method not in {"get", "post", "put", "patch", "delete"}:
                continue
            for response in operation["responses"].values():
                for media in response.get("content", {}).values():
                    names = _properties(media.get("schema", {}), components, set())
                    leaked = {
                        name
                        for name in names
                        if ("password" in name or "hash" in name or "secret" in name)
                        and name not in NOT_PASSWORD_DATA
                    }
                    assert not leaked, (operation["operationId"], leaked)


def test_req_ad_016_passwords_are_accepted_only_in_request_bodies(
    generated: dict[str, Any],
) -> None:
    for operation_id, (_, _, operation) in admin_operations(generated).items():
        for parameter in operation.get("parameters", []):
            assert "password" not in parameter["name"], operation_id
    components = generated["components"]["schemas"]
    for name in ("AdminCreateAccountRequest", "AdminTemporaryPasswordRequest"):
        field = components[name]["properties"]["temporary_password"]
        assert field.get("format") == "password", name
        assert field.get("writeOnly") is True, name
