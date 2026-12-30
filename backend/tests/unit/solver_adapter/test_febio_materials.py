"""Stored materials of spec 003 in FEBio's form (REQ-RN-002, spec 003 research R11)."""

import pytest

from febio_platform.solver_adapter import Material, SolverError
from febio_platform.solver_adapter.internal.febio.materials import febio_material


@pytest.mark.parametrize(
    ("model", "parameters", "febio_type", "expected"),
    [
        (
            "linear_elastic",
            {"youngs_modulus_mpa": 210000.0, "poissons_ratio": 0.3},
            "isotropic elastic",
            {"E": 210000.0, "v": 0.3},
        ),
        (
            # Neo-Hooke from C10 and K: uncoupled Mooney-Rivlin with c2 = 0 (spike 2)
            "neo_hooke",
            {"c10_mpa": 0.409, "bulk_modulus_mpa": 81.0},
            "Mooney-Rivlin",
            {"c1": 0.409, "c2": 0.0, "k": 81.0},
        ),
        (
            "mooney_rivlin",
            {"c10_mpa": 0.3, "c01_mpa": 0.1, "bulk_modulus_mpa": 100.0},
            "Mooney-Rivlin",
            {"c1": 0.3, "c2": 0.1, "k": 100.0},
        ),
        (
            # FEBio's Yeoh takes C10, C20, C30 and K unchanged (solver spike 1)
            "yeoh",
            {"c10_mpa": 0.3901, "c20_mpa": -0.0048, "c30_mpa": 0.0015, "bulk_modulus_mpa": 2000.0},
            "Yeoh",
            {"c1": 0.3901, "c2": -0.0048, "c3": 0.0015, "k": 2000.0},
        ),
    ],
)
def test_req_rn_002_conversion(
    model: str, parameters: dict[str, float], febio_type: str, expected: dict[str, float]
) -> None:
    """REQ-RN-002: FEBio's material name and parameter names; density in t/mm³."""
    converted = febio_material(Material.from_stored(model, 1400.0, parameters))
    assert converted.type == febio_type
    values = dict(converted.parameters)
    assert values.pop("density") == pytest.approx(1.4e-9)
    assert values == pytest.approx(expected)
    assert set(values) == set(expected)


def test_req_rn_002_unknown_model_refused() -> None:
    with pytest.raises(SolverError, match="ogden"):
        febio_material(Material.from_stored("ogden", 1000.0, {"mu": 1.0}))
