"""The O-ring reference case of spec 003, entered through the API only.

Values: data-model.md, "Reference case as data". The file is the generated assembly with
the dimensions of the provided model (tests/fixtures/geometry/README.md).
"""

import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from febio_platform.materials import RUBBER_50_SHORE_A_ID, STEEL_ID
from tests.integration.geometry_helpers import create_setup, get_setup, upload

FIXED = {"x": True, "y": True, "z": True}
MOUNTING = {"dx_mm": 0, "dy_mm": -4.0, "dz_mm": 0}
MESH_SIZES = {"Housing": 0.4, "Seating": 1.0, "O-Ring": 0.1}
MATERIALS = {"Housing": STEEL_ID, "Seating": STEEL_ID, "O-Ring": RUBBER_50_SHORE_A_ID}
#: The partner's seal material as entered through the API (spec 010 "Reference Case").
YEOH = {
    "name": "Partner rubber (Yeoh)",
    "model": "yeoh",
    "density_kg_m3": 1400,
    "parameters": {
        "c10_mpa": 0.3901,
        "c20_mpa": -0.0048,
        "c30_mpa": 0.0015,
        "bulk_modulus_mpa": 2000,
    },
}


def ok(response: Any, status: int = 200) -> dict[str, Any]:
    assert response.status_code == status, response.text
    body: dict[str, Any] = response.json()
    return body


def name_parts_by_size(api: TestClient, setup_id: str) -> dict[str, str]:
    """Largest bounding box → Housing, the 17.29 mm part → Seating, the 1.5 mm high → O-Ring."""
    parts = get_setup(api, setup_id)["parts"]
    housing = max(parts, key=lambda p: p["dimensions_mm"]["x"])
    [seating] = [p for p in parts if abs(p["dimensions_mm"]["x"] - 17.29) < 0.01]
    [ring] = [p for p in parts if abs(p["dimensions_mm"]["y"] - 1.5) < 0.01]
    named = {
        "Housing": housing["part_id"],
        "Seating": seating["part_id"],
        "O-Ring": ring["part_id"],
    }
    assert len(set(named.values())) == 3
    for name, part_id in named.items():
        ok(api.patch(f"/api/v1/setups/{setup_id}/parts/{part_id}", json={"name": name}))
    return named


def enter_reference_case(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
    friction: float = 0.05,
    name: str = "O-ring reference",
    file_name: str = "assembly.step",
) -> tuple[str, dict[str, str]]:
    """Create the setup and enter every input; returns the setup ID and part IDs by name.

    ``file_name`` may name another generated assembly with the same overall sizes, such as
    the groove assembly with an interference fit (spec 010).
    """
    setup_id = create_setup(api, name)
    assert upload(api, setup_id, fixture_file(file_name)).status_code == 202
    run_jobs()
    run_jobs()  # geometry_revolution_analysis submitted after take-over (REQ-ME-016)
    parts = name_parts_by_size(api, setup_id)
    base = f"/api/v1/setups/{setup_id}"
    for part_name, material_id in MATERIALS.items():
        ok(
            api.put(
                f"{base}/parts/{parts[part_name]}/material", json={"material_id": str(material_id)}
            )
        )
    ok(api.put(f"{base}/parts/{parts['Seating']}/fixation", json=FIXED))
    ok(api.put(f"{base}/parts/{parts['Housing']}/movement", json=MOUNTING))
    for other in ("Housing", "Seating"):
        ok(
            api.post(
                f"{base}/contacts",
                json={
                    "part_a_id": parts["O-Ring"],
                    "part_b_id": parts[other],
                    "friction_coefficient": friction,
                },
            ),
            201,
        )
    for part_name, size in MESH_SIZES.items():
        ok(api.patch(f"{base}/parts/{parts[part_name]}", json={"max_mesh_size_mm": size}))
    return setup_id, parts


def inputs_by_part_name(setup: dict[str, Any]) -> dict[str, Any]:
    """Everything entered, without the IDs that differ between a setup and its copy."""
    names = {part["part_id"]: part["name"] for part in setup["parts"]}
    return {
        "parts": {
            part["name"]: {
                key: part[key]
                for key in (
                    "body_id",
                    "source_name",
                    "dimensions_mm",
                    "max_mesh_size_mm",
                    "held_stiff",
                    "material",
                    "fixation",
                    "movement",
                    "force",
                )
            }
            for part in setup["parts"]
        },
        "contacts": sorted(
            (
                sorted((names[c["part_a_id"]], names[c["part_b_id"]])),
                c["friction_coefficient"],
                c["warnings"],
            )
            for c in setup["contacts"]
        ),
        "geometry": setup["geometry"],
        "readiness": [(f["code"], f["message"]) for f in setup["readiness"]["findings"]],
    }
