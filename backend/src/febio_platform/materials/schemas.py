"""Public schemas of the materials module (spec 003, contracts/openapi.yaml; research R11).

``MaterialInput`` checks the parameters against the chosen model, so the same rules apply to
the API and to callers inside the backend. Units are fixed and part of the field names.
"""

from datetime import datetime
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    ValidationInfo,
    ValidatorFunctionWrapHandler,
    field_validator,
)
from pydantic_core import PydanticCustomError

MAX_NAME_LENGTH = 100
#: Range in which the hardness estimate may be used (REQ-SI-042).
MIN_SHORE_A = 30.0
MAX_SHORE_A = 90.0
SHORE_A_RANGE_MESSAGE = f"Enter a Shore A hardness from {MIN_SHORE_A:g} to {MAX_SHORE_A:g}."

# Strict: a text like "0.4" or a boolean is not a number here (REQ-SI-034).
_Positive = Annotated[float, Field(gt=0, allow_inf_nan=False, strict=True)]
_NotNegative = Annotated[float, Field(ge=0, allow_inf_nan=False, strict=True)]
# May be zero or negative: the higher Yeoh coefficients (REQ-SI-044).
_Finite = Annotated[float, Field(allow_inf_nan=False, strict=True)]
_ShoreA = Annotated[float, Field(ge=MIN_SHORE_A, le=MAX_SHORE_A, allow_inf_nan=False, strict=True)]


class MaterialModel(StrEnum):
    """The material models the platform knows (REQ-SI-033)."""

    LINEAR_ELASTIC = "linear_elastic"
    NEO_HOOKE = "neo_hooke"
    MOONEY_RIVLIN = "mooney_rivlin"
    YEOH = "yeoh"


class LinearElasticParameters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    youngs_modulus_mpa: _Positive = Field(description="Young's modulus E in MPa.")
    poissons_ratio: Annotated[float, Field(ge=0, lt=0.5, allow_inf_nan=False, strict=True)] = Field(
        description="Poisson's ratio ν, without unit."
    )


class NeoHookeParameters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    c10_mpa: _Positive = Field(description="Coefficient C10 in MPa.")
    bulk_modulus_mpa: _Positive = Field(description="Bulk modulus K in MPa.")


class MooneyRivlinParameters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    c10_mpa: _Positive = Field(description="Coefficient C10 in MPa.")
    c01_mpa: _NotNegative = Field(description="Coefficient C01 in MPa.")
    bulk_modulus_mpa: _Positive = Field(description="Bulk modulus K in MPa.")


class YeohParameters(BaseModel):
    """Yeoh model (REQ-SI-044): W = C10·(I1−3) + C20·(I1−3)² + C30·(I1−3)³ plus a volumetric
    term with bulk modulus K. A data sheet that gives D1 instead has K = 2 / D1."""

    model_config = ConfigDict(extra="forbid")

    c10_mpa: _Positive = Field(description="Coefficient C10 in MPa.")
    c20_mpa: _Finite = Field(description="Coefficient C20 in MPa; may be zero or negative.")
    c30_mpa: _Finite = Field(description="Coefficient C30 in MPa; may be zero or negative.")
    bulk_modulus_mpa: _Positive = Field(description="Bulk modulus K in MPa.")


MaterialParameters = (
    LinearElasticParameters | NeoHookeParameters | MooneyRivlinParameters | YeohParameters
)

#: The parameter set of each model. A further model is added here and in ``MaterialModel``.
PARAMETERS_BY_MODEL: dict[MaterialModel, type[MaterialParameters]] = {
    MaterialModel.LINEAR_ELASTIC: LinearElasticParameters,
    MaterialModel.NEO_HOOKE: NeoHookeParameters,
    MaterialModel.MOONEY_RIVLIN: MooneyRivlinParameters,
    MaterialModel.YEOH: YeohParameters,
}


def parse_parameters(model: MaterialModel, values: object) -> MaterialParameters:
    """The parameters of ``model``; raises ``pydantic.ValidationError`` naming each field."""
    return PARAMETERS_BY_MODEL[model].model_validate(values)


def _shore_a_or_range_error(value: object, handler: ValidatorFunctionWrapHandler) -> object:
    """One readable message that states the range, whatever was wrong (REQ-SI-042)."""
    try:
        return handler(value)
    except ValidationError:
        raise PydanticCustomError("shore_a_range", SHORE_A_RANGE_MESSAGE) from None


class MaterialInput(BaseModel):
    """What the user enters for a material (REQ-SI-033 to REQ-SI-035, REQ-SI-043)."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(examples=["NBR 70"])
    model: MaterialModel
    density_kg_m3: _Positive = Field(description="Density in kg/m³.", examples=[1250])
    parameters: MaterialParameters = Field(
        description="The parameter set of `model`; unknown keys are rejected.",
        examples=[{"c10_mpa": 0.92, "bulk_modulus_mpa": 183}],
    )
    estimated_from_shore_a: _ShoreA | None = Field(
        default=None,
        description=(
            "The Shore A hardness the coefficients were estimated from; only with model "
            "`neo_hooke` (REQ-SI-043)."
        ),
    )

    @field_validator("name")
    @classmethod
    def _check_name(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise PydanticCustomError("name_empty", "The name must not be empty.")
        if len(trimmed) > MAX_NAME_LENGTH:
            raise PydanticCustomError(
                "name_too_long", f"The name must have at most {MAX_NAME_LENGTH} characters."
            )
        return trimmed

    @field_validator("parameters", mode="wrap")
    @classmethod
    def _check_parameters(
        cls, value: object, handler: ValidatorFunctionWrapHandler, info: ValidationInfo
    ) -> object:
        model = info.data.get("model")
        if model is None:
            return value  # the model itself is reported; its parameters cannot be judged
        expected = PARAMETERS_BY_MODEL[model]
        return value if isinstance(value, expected) else parse_parameters(model, value)

    @field_validator("estimated_from_shore_a", mode="wrap")
    @classmethod
    def _check_hardness(
        cls, value: object, handler: ValidatorFunctionWrapHandler, info: ValidationInfo
    ) -> object:
        hardness = _shore_a_or_range_error(value, handler)
        if hardness is not None and info.data.get("model") not in (None, MaterialModel.NEO_HOOKE):
            raise PydanticCustomError(
                "hardness_without_neo_hooke",
                "A hardness can only be stored with a Neo-Hooke material.",
            )
        return hardness


class MaterialView(BaseModel):
    """One material of the library (REQ-SI-030)."""

    material_id: UUID
    name: str
    model: MaterialModel
    density_kg_m3: float
    parameters: MaterialParameters
    predefined: bool = Field(
        description="Predefined materials cannot be changed or deleted (REQ-SI-037)."
    )
    estimated_from_shore_a: float | None = None
    version: int = Field(
        description=(
            "Starts at 1 and grows by 1 with every change. Changes name it in `If-Match` "
            "(REQ-GR-050, REQ-GR-052)."
        )
    )
    created_at: datetime
    updated_at: datetime
    last_changed_by: str | None = Field(
        description=(
            "Display name of the account that made the last change; null when it is not known "
            "(items last changed before spec 011, predefined materials). REQ-GR-061."
        ),
        examples=["Bert Schmidt"],
    )
    last_changed_by_me: bool = Field(
        description=(
            "Whether the signed-in account made the last change; false when it is not known. "
            "REQ-GR-061."
        )
    )
    last_changed_at: datetime = Field(description="Time of the last change (REQ-GR-061).")
    owner_display_name: str | None = Field(
        description=(
            "Display name of the owner; null for predefined materials and for materials from "
            "before spec 006 that were not transferred. REQ-OW-013."
        ),
        examples=["Anna Schmidt"],
    )
    owner_is_active: bool | None = Field(
        description=(
            "Whether the owner's account is active; null when the material has no owner and "
            "for predefined materials. REQ-AD-036."
        ),
    )
    may_change: bool = Field(
        description=(
            "True exactly when the signed-in account owns the material and may change and "
            "delete it (REQ-OW-014). Always false for predefined materials and materials "
            "without an owner."
        ),
    )
    warnings: list[str] = Field(
        description=(
            "Readable warnings about the values, for example Yeoh coefficients that lose "
            "their stiffness at larger strains (REQ-SI-108). Empty when there is none."
        ),
    )


class HardnessInput(BaseModel):
    """A Shore A hardness to estimate Neo-Hooke coefficients from (REQ-SI-041, REQ-SI-042)."""

    model_config = ConfigDict(extra="forbid")

    shore_a: _ShoreA = Field(examples=[70])

    @field_validator("shore_a", mode="wrap")
    @classmethod
    def _check_hardness(cls, value: object, handler: ValidatorFunctionWrapHandler) -> object:
        return _shore_a_or_range_error(value, handler)


class HardnessEstimate(BaseModel):
    """Neo-Hooke coefficients estimated from a hardness (research R12)."""

    shore_a: float
    youngs_modulus_mpa: float
    c10_mpa: float
    bulk_modulus_mpa: float
