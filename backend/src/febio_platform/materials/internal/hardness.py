"""Neo-Hooke coefficients from Shore A hardness (REQ-SI-041, REQ-SI-042; research R12).

Gent's relation between indentation hardness and Young's modulus: A. N. Gent, "On the
relation between indentation hardness and Young's modulus", Rubber Chemistry and Technology
31 (4), 1958, 896-906, doi:10.5254/1.3542351. The constants are the ones research R12 records
and checked against two secondary sources. A fixed formula: no measurement, no model call.
"""

import math

from febio_platform.materials.schemas import (
    MAX_SHORE_A,
    MIN_SHORE_A,
    SHORE_A_RANGE_MESSAGE,
    HardnessEstimate,
)

#: Rubber is treated as nearly incompressible; 0.5 exactly would make the bulk modulus infinite.
POISSONS_RATIO = 0.495
#: The estimate is a rule of thumb; more digits would claim an accuracy it does not have.
SIGNIFICANT_DIGITS = 3


def _rounded(value: float) -> float:
    return float(f"{value:.{SIGNIFICANT_DIGITS}g}")


def estimate_neo_hooke_from_shore_a(shore_a: float) -> HardnessEstimate:
    """Estimate E, C10 and K in MPa for a hardness from 30 to 90 Shore A.

    Raises ``ValueError`` for a hardness outside the range or not a finite number.
    """
    if not (math.isfinite(shore_a) and MIN_SHORE_A <= shore_a <= MAX_SHORE_A):
        raise ValueError(SHORE_A_RANGE_MESSAGE)
    youngs_modulus = 0.0981 * (56 + 7.62336 * shore_a) / (0.137505 * (254 - 2.54 * shore_a))
    shear_modulus = youngs_modulus / 3  # incompressible: E = 3 G
    bulk_modulus = 2 * shear_modulus * (1 + POISSONS_RATIO) / (3 * (1 - 2 * POISSONS_RATIO))
    return HardnessEstimate(
        shore_a=shore_a,
        youngs_modulus_mpa=_rounded(youngs_modulus),
        c10_mpa=_rounded(shear_modulus / 2),
        bulk_modulus_mpa=_rounded(bulk_modulus),
    )
