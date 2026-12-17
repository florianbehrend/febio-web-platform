"""Warnings about Yeoh values (REQ-SI-108; research R11, data-model.md "Warnings").

The values are valid and are saved; the rules only say that they are worth a second look.
"""

import pytest

from febio_platform.materials import material_warnings
from febio_platform.materials.schemas import (
    LinearElasticParameters,
    MaterialParameters,
    MooneyRivlinParameters,
    NeoHookeParameters,
    YeohParameters,
)

STIFFNESS = "loses its stiffness"
BULK = "bulk modulus"


def yeoh(
    c10: float = 0.3901, c20: float = -0.0048, c30: float = 0.0015, k: float = 2000
) -> YeohParameters:
    """The reference values of the project partner unless changed."""
    return YeohParameters(c10_mpa=c10, c20_mpa=c20, c30_mpa=c30, bulk_modulus_mpa=k)


def test_req_si_108_the_reference_values_give_no_warning() -> None:
    assert material_warnings(yeoh()) == []


@pytest.mark.parametrize(
    ("c20", "c30"),
    [
        (0.0, 0.0),  # Neo-Hooke written as Yeoh
        (0.1, 0.0),
        (0.0, 0.1),
        (0.1, 0.1),
        (-0.1, 0.1),  # C20² = 0.01 < 3 · 0.3901 · 0.1 = 0.117
        (-0.34, 0.1),  # just inside: C20² = 0.1156
    ],
)
def test_req_si_108_values_that_keep_their_stiffness_give_no_warning(
    c20: float, c30: float
) -> None:
    assert material_warnings(yeoh(c20=c20, c30=c30)) == []


@pytest.mark.parametrize(
    ("c20", "c30"),
    [
        (-5.0, -5.0),  # the example of issue 116
        (0.1, -0.001),  # a negative C30 wins at large strains whatever C20 is
        (0.0, -0.001),
        (-0.001, 0.0),  # nothing holds against a negative C20
        (-0.35, 0.1),  # just outside: C20² = 0.1225 > 0.117
    ],
)
def test_req_si_108_values_that_lose_their_stiffness_are_warned_about(
    c20: float, c30: float
) -> None:
    [warning] = material_warnings(yeoh(c20=c20, c30=c30))
    assert STIFFNESS in warning
    assert "C20" in warning and "C30" in warning


def test_req_si_108_the_limit_itself_is_warned_about() -> None:
    """C20² = 3 · C10 · C30: the slope touches zero, so the stiffness is lost at one strain."""
    [warning] = material_warnings(yeoh(c10=3.0, c20=-3.0, c30=1.0))
    assert STIFFNESS in warning


@pytest.mark.parametrize(
    ("k", "warned"), [(0.001, True), (39.0, True), (39.01, False), (40, False)]
)
def test_req_si_108_a_bulk_modulus_below_100_times_c10_is_warned_about(
    k: float, warned: bool
) -> None:
    """C10 = 0.3901 MPa, so the limit is 39.01 MPa; a D1 of 0.001 typed in as K is far below."""
    warnings = material_warnings(yeoh(k=k))
    assert len(warnings) == (1 if warned else 0)
    if warned:
        assert BULK in warnings[0]
        assert "100 times C10" in warnings[0]
        assert "K = 2 / D1" in warnings[0]


def test_req_si_108_both_warnings_come_in_a_fixed_order() -> None:
    stiffness, bulk = material_warnings(yeoh(c20=-5, c30=-5, k=0.001))
    assert STIFFNESS in stiffness
    assert BULK in bulk


@pytest.mark.parametrize(
    "parameters",
    [
        LinearElasticParameters(youngs_modulus_mpa=210000, poissons_ratio=0.3),
        NeoHookeParameters(c10_mpa=0.409, bulk_modulus_mpa=0.001),
        MooneyRivlinParameters(c10_mpa=0.3, c01_mpa=0.1, bulk_modulus_mpa=0.001),
    ],
    ids=lambda parameters: type(parameters).__name__,
)
def test_req_si_108_the_other_models_have_no_rules(parameters: MaterialParameters) -> None:
    assert material_warnings(parameters) == []
