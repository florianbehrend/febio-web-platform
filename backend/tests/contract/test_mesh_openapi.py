"""Mesh generation OpenAPI contract (REQ-ME-062, specs/009 contracts/openapi.yaml)."""

from pathlib import Path
from typing import Any

import pytest
import yaml

from febio_platform.app.main import create_app
from tests.conftest import REPO_ROOT, make_settings

DESIGN_PATH = REPO_ROOT / "specs/009-mesh-generation/contracts/openapi.yaml"

MESH_OPS = {
    "startSetupMesh",
    "getSetupMesh",
    "deleteSetupMesh",
    "dismissSetupMeshFailure",
    "getSetupMeshPreview",
}

MESH_PATHS = {
    "/api/v1/setups/{setup_id}/mesh",
    "/api/v1/setups/{setup_id}/mesh/failure",
    "/api/v1/setups/{setup_id}/mesh/preview",
}


@pytest.fixture(scope="module")
def design() -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(Path(DESIGN_PATH).read_text(encoding="utf-8"))
    return data


@pytest.fixture(scope="module")
def generated() -> dict[str, Any]:
    return create_app(make_settings()).openapi()


def test_req_me_062_design_paths_and_operations(design: dict[str, Any]) -> None:
    assert MESH_PATHS <= set(design["paths"])
    ops = {
        op["operationId"]
        for path in design["paths"].values()
        for method, op in path.items()
        if method in {"get", "post", "put", "patch", "delete"}
    }
    assert MESH_OPS <= ops


def test_req_me_062_generated_includes_mesh_paths_and_schemas(
    generated: dict[str, Any],
) -> None:
    assert MESH_PATHS <= set(generated["paths"])
    schemas = generated["components"]["schemas"]
    assert "MeshView" in schemas
    assert "MeshPartStats" in schemas
    assert "GeometryAnalysis" in schemas
    assert "mesh" in schemas["SetupDetail"]["properties"]
    assert "geometry_analysis" in schemas["SetupDetail"]["properties"]
    kind = schemas["MeshView"]["properties"]["kind"]
    assert "full3d" not in str(kind)

    ops = {
        op.get("operationId")
        for path in generated["paths"].values()
        for method, op in path.items()
        if method in {"get", "post", "put", "patch", "delete"} and isinstance(op, dict)
    }
    assert MESH_OPS <= ops
