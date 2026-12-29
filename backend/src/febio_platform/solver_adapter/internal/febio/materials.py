"""Stored materials of spec 003 in FEBio 4's form (REQ-RN-002, spec 003 research R11).

FEBio works in mm, N, MPa and s, so its density unit is t/mm³ (1 kg/m³ = 1e-12 t/mm³). The
rubber models are FEBio's uncoupled forms, whose volumetric term takes the bulk modulus ``k``:

- Neo-Hooke (C10, K) is FEBio's ``Mooney-Rivlin`` with ``c2 = 0``: W = C10·(Ī1 − 3) + U(J),
  the form of spec 003 and of solver spike 2;
- Mooney-Rivlin (C10, C01, K) is ``Mooney-Rivlin`` with ``c1 = C10``, ``c2 = C01``;
- Yeoh (C10, C20, C30, K) is ``Yeoh`` with ``c1`` to ``c3`` unchanged (solver spike 1);
- linear elastic (E, ν) is ``isotropic elastic``. FEBio uses it for large deformations as a
  Saint Venant–Kirchhoff material, which matches linear elasticity for small strains only.

``tests/integration/solver_adapter/test_material_checks.py`` checks every mapping against an
analytical single-element response in FEBio.
"""

from dataclasses import dataclass

from febio_platform.solver_adapter import Material, SolverError

#: kg/m³ → t/mm³.
DENSITY_FACTOR = 1e-12


@dataclass(frozen=True)
class FebioMaterial:
    """FEBio's material ``type`` and its parameters in the order they are written."""

    type: str
    parameters: tuple[tuple[str, float], ...]


def febio_material(material: Material) -> FebioMaterial:
    """Convert one stored material; raise ``SolverError`` for a model FEBio is not given."""
    p = material.parameter
    density = ("density", material.density_kg_m3 * DENSITY_FACTOR)
    try:
        match material.model:
            case "linear_elastic":
                return FebioMaterial(
                    "isotropic elastic",
                    (density, ("E", p("youngs_modulus_mpa")), ("v", p("poissons_ratio"))),
                )
            case "neo_hooke":
                return FebioMaterial(
                    "Mooney-Rivlin",
                    (density, ("c1", p("c10_mpa")), ("c2", 0.0), ("k", p("bulk_modulus_mpa"))),
                )
            case "mooney_rivlin":
                return FebioMaterial(
                    "Mooney-Rivlin",
                    (
                        density,
                        ("c1", p("c10_mpa")),
                        ("c2", p("c01_mpa")),
                        ("k", p("bulk_modulus_mpa")),
                    ),
                )
            case "yeoh":
                return FebioMaterial(
                    "Yeoh",
                    (
                        density,
                        ("c1", p("c10_mpa")),
                        ("c2", p("c20_mpa")),
                        ("c3", p("c30_mpa")),
                        ("k", p("bulk_modulus_mpa")),
                    ),
                )
    except KeyError as exc:
        raise SolverError(f"material {material.model}: {exc.args[0]}") from exc
    raise SolverError(f"material model {material.model} cannot be converted for FEBio")
