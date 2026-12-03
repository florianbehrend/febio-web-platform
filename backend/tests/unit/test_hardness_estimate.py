"""Neo-Hooke coefficients from Shore A hardness (REQ-SI-041, REQ-SI-042; research R12)."""

import math

import pytest

from febio_platform.materials import estimate_neo_hooke_from_shore_a


def test_req_si_041_the_estimate_for_50_shore_a_is_the_one_of_research_r12() -> None:
    estimate = estimate_neo_hooke_from_shore_a(50)
    assert estimate.shore_a == 50
    assert estimate.youngs_modulus_mpa == pytest.approx(2.456, rel=0.005)
    assert estimate.c10_mpa == pytest.approx(0.409, rel=0.005)
    assert estimate.bulk_modulus_mpa == pytest.approx(81.6, rel=0.005)


def test_req_si_041_the_estimate_is_given_with_three_significant_digits() -> None:
    # A rule of thumb; more digits would claim an accuracy it does not have. The predefined
    # rubber stores exactly these values (REQ-SI-032).
    estimate = estimate_neo_hooke_from_shore_a(50)
    assert (estimate.c10_mpa, estimate.bulk_modulus_mpa) == (0.409, 81.6)


def test_req_si_041_a_harder_rubber_is_stiffer() -> None:
    estimates = [estimate_neo_hooke_from_shore_a(hardness) for hardness in range(30, 91)]
    for softer, harder in zip(estimates, estimates[1:], strict=False):
        assert harder.youngs_modulus_mpa > softer.youngs_modulus_mpa
        assert harder.c10_mpa > softer.c10_mpa
        assert harder.bulk_modulus_mpa > softer.bulk_modulus_mpa


@pytest.mark.parametrize("hardness", [30, 30.0, 62.5, 90])
def test_req_si_042_the_limits_of_the_range_are_accepted(hardness: float) -> None:
    assert estimate_neo_hooke_from_shore_a(hardness).c10_mpa > 0


@pytest.mark.parametrize("hardness", [29.9, 90.1, 0, -5, math.nan, math.inf])
def test_req_si_042_a_hardness_outside_30_to_90_is_refused(hardness: float) -> None:
    with pytest.raises(ValueError, match="30 to 90"):
        estimate_neo_hooke_from_shore_a(hardness)
