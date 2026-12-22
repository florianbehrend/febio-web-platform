"""Validation of material input (REQ-SI-033 to REQ-SI-035, REQ-SI-043, REQ-SI-044)."""

from typing import Any

import pytest
from pydantic import ValidationError

from febio_platform.materials.schemas import (
    LinearElasticParameters,
    MaterialInput,
    MaterialModel,
    MooneyRivlinParameters,
    NeoHookeParameters,
    YeohParameters,
)

VALID_PARAMETERS: dict[str, dict[str, float]] = {
    "linear_elastic": {"youngs_modulus_mpa": 210000, "poissons_ratio": 0.3},
    "neo_hooke": {"c10_mpa": 0.409, "bulk_modulus_mpa": 81.6},
    "mooney_rivlin": {"c10_mpa": 0.3, "c01_mpa": 0.08, "bulk_modulus_mpa": 80},
    # the project partner's rubber for the reference case (#75)
    "yeoh": {"c10_mpa": 0.3901, "c20_mpa": -0.0048, "c30_mpa": 0.0015, "bulk_modulus_mpa": 2000},
}


def material(model: str = "neo_hooke", **changes: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "name": "Rubber",
        "model": model,
        "density_kg_m3": 1400,
        "parameters": dict(VALID_PARAMETERS[model]),
    }
    body.update(changes)
    return body


def with_parameter(model: str, key: str, value: Any) -> dict[str, Any]:
    body = material(model)
    body["parameters"][key] = value
    return body


def error_fields(body: dict[str, Any]) -> list[str]:
    with pytest.raises(ValidationError) as caught:
        MaterialInput.model_validate(body)
    return sorted(".".join(str(part) for part in error["loc"]) for error in caught.value.errors())


@pytest.mark.parametrize(
    ("model", "parameter_type"),
    [
        ("linear_elastic", LinearElasticParameters),
        ("neo_hooke", NeoHookeParameters),
        ("mooney_rivlin", MooneyRivlinParameters),
        ("yeoh", YeohParameters),
    ],
)
def test_req_si_033_each_model_has_its_own_parameter_set(model: str, parameter_type: type) -> None:
    parsed = MaterialInput.model_validate(material(model))
    assert parsed.model is MaterialModel(model)
    assert type(parsed.parameters) is parameter_type
    assert parsed.parameters.model_dump() == VALID_PARAMETERS[model]


@pytest.mark.parametrize("model", sorted(VALID_PARAMETERS))
def test_req_si_034_a_missing_parameter_is_named(model: str) -> None:
    for key in VALID_PARAMETERS[model]:
        body = material(model)
        del body["parameters"][key]
        assert error_fields(body) == [f"parameters.{key}"]


def test_req_si_034_parameters_of_another_model_are_refused() -> None:
    body = material("neo_hooke", parameters=VALID_PARAMETERS["linear_elastic"])
    assert error_fields(body) == [
        "parameters.bulk_modulus_mpa",
        "parameters.c10_mpa",
        "parameters.poissons_ratio",
        "parameters.youngs_modulus_mpa",
    ]
    assert error_fields(with_parameter("neo_hooke", "c01_mpa", 0.1)) == ["parameters.c01_mpa"]


@pytest.mark.parametrize("value", ["0.4", "stiff", None, True, [0.4], float("nan"), float("inf")])
def test_req_si_034_a_parameter_must_be_a_finite_number(value: Any) -> None:
    assert error_fields(with_parameter("neo_hooke", "c10_mpa", value)) == ["parameters.c10_mpa"]
    assert error_fields(material(density_kg_m3=value)) == ["density_kg_m3"]


@pytest.mark.parametrize(
    ("model", "key"),
    [
        ("linear_elastic", "youngs_modulus_mpa"),
        ("neo_hooke", "c10_mpa"),
        ("neo_hooke", "bulk_modulus_mpa"),
        ("mooney_rivlin", "c10_mpa"),
        ("mooney_rivlin", "bulk_modulus_mpa"),
        ("yeoh", "c10_mpa"),
        ("yeoh", "bulk_modulus_mpa"),
    ],
)
def test_req_si_034_stiffness_values_must_be_above_zero(model: str, key: str) -> None:
    for value in (0, -1.5):
        assert error_fields(with_parameter(model, key, value)) == [f"parameters.{key}"]
    assert MaterialInput.model_validate(with_parameter(model, key, 1e-6))


def test_req_si_034_density_must_be_above_zero() -> None:
    for value in (0, -7850):
        assert error_fields(material(density_kg_m3=value)) == ["density_kg_m3"]


def test_req_si_034_poissons_ratio_is_from_0_to_below_one_half() -> None:
    for value in (0, 0.3, 0.499):
        assert MaterialInput.model_validate(
            with_parameter("linear_elastic", "poissons_ratio", value)
        )
    for value in (0.5, 0.6, -0.01):
        fields = error_fields(with_parameter("linear_elastic", "poissons_ratio", value))
        assert fields == ["parameters.poissons_ratio"]


def test_req_si_034_c01_may_be_zero_but_not_negative() -> None:
    assert MaterialInput.model_validate(with_parameter("mooney_rivlin", "c01_mpa", 0))
    assert error_fields(with_parameter("mooney_rivlin", "c01_mpa", -0.1)) == ["parameters.c01_mpa"]


@pytest.mark.parametrize("key", ["c20_mpa", "c30_mpa"])
def test_req_si_044_the_higher_yeoh_coefficients_may_be_zero_or_negative(key: str) -> None:
    for value in (-0.0048, 0, 0.0015):
        stored = MaterialInput.model_validate(with_parameter("yeoh", key, value))
        assert getattr(stored.parameters, key) == value
    for value in ("0.1", None, float("nan"), float("inf")):
        assert error_fields(with_parameter("yeoh", key, value)) == [f"parameters.{key}"]


def test_req_si_044_yeoh_takes_three_coefficients_and_the_bulk_modulus() -> None:
    stored = MaterialInput.model_validate(material("yeoh"))
    assert stored.parameters == YeohParameters(
        c10_mpa=0.3901, c20_mpa=-0.0048, c30_mpa=0.0015, bulk_modulus_mpa=2000
    )
    assert error_fields(material("yeoh", parameters={"c10_mpa": 0.39})) == [
        "parameters.bulk_modulus_mpa",
        "parameters.c20_mpa",
        "parameters.c30_mpa",
    ]
    assert error_fields(with_parameter("yeoh", "c01_mpa", 0.1)) == ["parameters.c01_mpa"]


def test_req_si_034_every_invalid_field_is_listed_at_once() -> None:
    body = material("mooney_rivlin", name="", density_kg_m3=-1)
    body["parameters"] = {"c10_mpa": 0, "c01_mpa": -1}
    assert error_fields(body) == [
        "density_kg_m3",
        "name",
        "parameters.bulk_modulus_mpa",
        "parameters.c01_mpa",
        "parameters.c10_mpa",
    ]


def test_req_si_034_unknown_fields_and_models_are_refused() -> None:
    assert error_fields(material(colour="black")) == ["colour"]
    assert error_fields({**material(), "model": "ogden"}) == ["model"]


def test_req_si_035_the_name_is_trimmed_and_has_1_to_100_characters() -> None:
    assert MaterialInput.model_validate(material(name="  NBR 70  ")).name == "NBR 70"
    assert MaterialInput.model_validate(material(name="x" * 100)).name == "x" * 100
    for name in ("", "   ", "x" * 101):
        assert error_fields(material(name=name)) == ["name"]


def test_req_si_043_the_hardness_belongs_to_neo_hooke_only() -> None:
    assert (
        MaterialInput.model_validate(material(estimated_from_shore_a=70)).estimated_from_shore_a
        == 70
    )
    assert MaterialInput.model_validate(material()).estimated_from_shore_a is None
    assert (
        MaterialInput.model_validate(material(estimated_from_shore_a=None)).estimated_from_shore_a
        is None
    )
    for model in ("linear_elastic", "mooney_rivlin", "yeoh"):
        assert error_fields(material(model, estimated_from_shore_a=70)) == [
            "estimated_from_shore_a"
        ]


@pytest.mark.parametrize("hardness", [29.9, 90.1, float("nan"), "70"])
def test_req_si_043_the_hardness_is_within_30_to_90(hardness: Any) -> None:
    assert error_fields(material(estimated_from_shore_a=hardness)) == ["estimated_from_shore_a"]
    for value in (30, 90):
        assert MaterialInput.model_validate(material(estimated_from_shore_a=value))
