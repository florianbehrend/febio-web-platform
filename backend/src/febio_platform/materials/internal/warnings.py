"""Warnings about material values that are valid but worth a second look (REQ-SI-108).

Only the Yeoh model has rules (research R11; data-model.md, "Warnings"). The values are
saved all the same: a material can still be usable at the small strains of one run.
"""

from febio_platform.materials.schemas import MaterialParameters, YeohParameters

#: A bulk modulus below this many times C10 is reported as unusually low.
BULK_MODULUS_LOW_BELOW_TIMES_C10 = 100.0

STIFFNESS_LOST_WARNING = (
    "With these values of C20 and C30 the material loses its stiffness at larger strains, "
    "so a simulation may not converge. Check the coefficients."
)
BULK_MODULUS_LOW_WARNING = (
    f"The bulk modulus is below {BULK_MODULUS_LOW_BELOW_TIMES_C10:g} times C10, which is "
    "unusually low for rubber. A data sheet that gives D1 has K = 2 / D1."
)


def _keeps_stiffness(values: YeohParameters) -> bool:
    """Whether dW/dI1 = C10 + 2·C20·x + 3·C30·x² stays above zero for every x = I1 − 3 ≥ 0.

    C10 is above zero, so the slope starts positive. It stays positive when the highest term
    does not pull it down (C30 ≥ 0) and a negative C20 never brings it to zero (no real root).
    """
    c10, c20, c30 = values.c10_mpa, values.c20_mpa, values.c30_mpa
    return c30 >= 0 and (c20 >= 0 or c20 * c20 < 3 * c10 * c30)


def material_warnings(parameters: MaterialParameters) -> list[str]:
    """Readable warnings for these values, in a fixed order; empty when there is none."""
    if not isinstance(parameters, YeohParameters):
        return []
    warnings = []
    if not _keeps_stiffness(parameters):
        warnings.append(STIFFNESS_LOST_WARNING)
    if parameters.bulk_modulus_mpa < BULK_MODULUS_LOW_BELOW_TIMES_C10 * parameters.c10_mpa:
        warnings.append(BULK_MODULUS_LOW_WARNING)
    return warnings
