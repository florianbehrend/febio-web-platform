"""The changes that a material's history entries hold (spec 014, data-model.md "Field codes")."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Self

from febio_platform.core.history import Change, change, changed
from febio_platform.materials.internal.models import Material
from febio_platform.materials.schemas import PARAMETERS_BY_MODEL, MaterialModel


@dataclass(frozen=True)
class Values:
    """What the user enters for a material (REQ-CH-011)."""

    name: str
    model: str
    density_kg_m3: float
    parameters: Mapping[str, float]
    estimated_from_shore_a: float | None

    @classmethod
    def of(cls, material: Material) -> Self:
        return cls(
            name=material.name,
            model=material.model,
            density_kg_m3=material.density_kg_m3,
            parameters=dict(material.parameters),
            estimated_from_shore_a=material.estimated_from_shore_a,
        )


def _parameter_unit(parameter: str) -> str | None:
    """The unit is part of the field name; Poisson's ratio has none (REQ-SI-040)."""
    return "MPa" if parameter.endswith("_mpa") else None


def edited(old: Values, new: Values) -> list[Change]:
    """One change per value that differs, empty when nothing did (REQ-CH-005, REQ-CH-006).

    Another model has other parameters: those of the old one go, those of the new one come. The
    order is that of the input screen, the old model's parameters first.
    """
    parameters = [
        changed(
            "material.parameter",
            old.parameters.get(name),
            new.parameters.get(name),
            subject={"parameter": name},
            unit=_parameter_unit(name),
        )
        for name in _in_screen_order(old, new)
    ]
    changes = [
        changed("material.name", old.name, new.name),
        changed("material.model", old.model, new.model),
        changed("material.density", old.density_kg_m3, new.density_kg_m3, unit="kg/m3"),
        *parameters,
        changed(
            "material.hardness",
            old.estimated_from_shore_a,
            new.estimated_from_shore_a,
            unit="Shore A",
        ),
    ]
    return [item for item in changes if item is not None]


def _in_screen_order(old: Values, new: Values) -> list[str]:
    """From the schemas: the stored parameters are JSONB, which keeps no order."""
    fields = (
        name
        for values in (old, new)
        for name in PARAMETERS_BY_MODEL[MaterialModel(values.model)].model_fields
    )
    return list(dict.fromkeys(fields))


def copied_from(original: str) -> list[Change]:
    return [change("material.source", None, original)]
