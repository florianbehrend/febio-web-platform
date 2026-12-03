"""Validation of fixations, movements, forces and contacts, and the conflict rule
(REQ-SI-050, REQ-SI-053, REQ-SI-054, REQ-SI-061, REQ-SI-062)."""

import uuid
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from febio_platform.simulation_setup.internal.loads import (
    FRICTION_HIGH_WARNING,
    conflicting_directions,
    contact_warnings,
)
from febio_platform.simulation_setup.schemas import (
    ContactInput,
    ContactUpdate,
    Fixation,
    Force,
    Movement,
)

A, B = uuid.uuid4(), uuid.uuid4()


def errors(model: type[BaseModel], body: dict[str, Any]) -> list[tuple[str, str]]:
    with pytest.raises(ValidationError) as caught:
        model.model_validate(body)
    return sorted(
        (".".join(str(part) for part in error["loc"]), error["msg"])
        for error in caught.value.errors()
    )


def fields(model: type[BaseModel], body: dict[str, Any]) -> list[str]:
    return [field for field, _ in errors(model, body)]


@pytest.mark.parametrize(
    "body",
    [
        {"x": True, "y": True, "z": True},
        {"x": False, "y": True, "z": False},
        {"x": True, "y": False, "z": True},
    ],
)
def test_req_si_050_a_fixation_holds_any_combination_of_directions(body: dict[str, bool]) -> None:
    assert Fixation.model_validate(body).model_dump() == body


def test_req_si_050_a_fixation_needs_at_least_one_direction() -> None:
    [(field, message)] = errors(Fixation, {"x": False, "y": False, "z": False})
    assert field == ""
    assert "at least one direction" in message


@pytest.mark.parametrize("value", ["true", 1, 0, None, "y"])
def test_req_si_050_fixation_directions_are_true_or_false(value: Any) -> None:
    assert fields(Fixation, {"x": value, "y": True, "z": False}) == ["x"]
    assert fields(Fixation, {"x": True, "y": True}) == ["z"]
    assert fields(Fixation, {"x": True, "y": True, "z": True, "rx": True}) == ["rx"]


VECTORS: list[tuple[type[BaseModel], tuple[str, str, str], str]] = [
    (Movement, ("dx_mm", "dy_mm", "dz_mm"), "movement"),
    (Force, ("fx_n", "fy_n", "fz_n"), "force"),
]


@pytest.mark.parametrize(("model", "keys", "_"), VECTORS)
def test_req_si_051_052_a_vector_keeps_its_components_exactly(
    model: type[BaseModel], keys: tuple[str, str, str], _: str
) -> None:
    for values in ((0, -4.0, 0), (1.5, 0, -2.25), (0, 0, 1e-9), (-3, -4, -5)):
        body = dict(zip(keys, values, strict=True))
        assert model.model_validate(body).model_dump() == body


@pytest.mark.parametrize(("model", "keys", "noun"), VECTORS)
def test_req_si_053_a_vector_of_zero_length_is_refused_with_the_reason(
    model: type[BaseModel], keys: tuple[str, str, str], noun: str
) -> None:
    for zero in (0, 0.0, -0.0):
        [(field, message)] = errors(model, dict.fromkeys(keys, zero))
        assert field == ""
        assert noun in message
        assert "zero" in message


@pytest.mark.parametrize(("model", "keys", "_"), VECTORS)
@pytest.mark.parametrize("value", ["4", "down", None, True, [1], float("nan"), float("inf")])
def test_req_si_053_a_component_must_be_a_finite_number(
    model: type[BaseModel], keys: tuple[str, str, str], _: str, value: Any
) -> None:
    for key in keys:
        body = {**dict.fromkeys(keys, 1.0), key: value}
        assert fields(model, body) == [key]


@pytest.mark.parametrize(("model", "keys", "_"), VECTORS)
def test_req_si_053_missing_and_unknown_components_are_named(
    model: type[BaseModel], keys: tuple[str, str, str], _: str
) -> None:
    assert fields(model, {keys[0]: 1.0, keys[1]: 0}) == [keys[2]]
    assert fields(model, {**dict.fromkeys(keys, 1.0), "torque": 1}) == ["torque"]


def test_req_si_054_a_direction_cannot_be_fixed_and_moved() -> None:
    fixed_y = Fixation(x=False, y=True, z=False)
    assert conflicting_directions(fixed_y, Movement(dx_mm=0, dy_mm=-4.0, dz_mm=0)) == ["y"]
    assert conflicting_directions(fixed_y, Movement(dx_mm=1, dy_mm=0, dz_mm=2)) == []
    everything = Fixation(x=True, y=True, z=True)
    assert conflicting_directions(everything, Movement(dx_mm=1, dy_mm=0, dz_mm=-2)) == ["x", "z"]
    assert conflicting_directions(None, Movement(dx_mm=1, dy_mm=1, dz_mm=1)) == []
    assert conflicting_directions(everything, None) == []


def test_req_si_060_a_contact_joins_two_different_parts() -> None:
    contact = ContactInput.model_validate(
        {"part_a_id": str(A), "part_b_id": str(B), "friction_coefficient": 0.05}
    )
    assert (contact.part_a_id, contact.part_b_id, contact.friction_coefficient) == (A, B, 0.05)
    assert ContactInput.model_validate(
        {"part_a_id": str(A), "part_b_id": str(B), "friction_coefficient": 0}
    )


def test_req_si_061_the_same_part_on_both_sides_is_refused() -> None:
    body = {"part_a_id": str(A), "part_b_id": str(A), "friction_coefficient": 0.05}
    [(field, message)] = errors(ContactInput, body)
    assert field == "part_b_id"
    assert "different" in message


@pytest.mark.parametrize("value", [-0.1, -1, "0.05", "smooth", None, True, float("nan")])
def test_req_si_061_friction_is_a_number_of_zero_or_more(value: Any) -> None:
    body = {"part_a_id": str(A), "part_b_id": str(B), "friction_coefficient": value}
    assert fields(ContactInput, body) == ["friction_coefficient"]
    assert fields(ContactUpdate, {"friction_coefficient": value}) == ["friction_coefficient"]


def test_req_si_061_missing_and_unknown_contact_fields_are_named() -> None:
    assert fields(ContactInput, {"part_a_id": str(A)}) == ["friction_coefficient", "part_b_id"]
    assert fields(ContactUpdate, {}) == ["friction_coefficient"]
    assert fields(ContactUpdate, {"friction_coefficient": 0.1, "part_a_id": str(A)}) == [
        "part_a_id"
    ]


def test_req_si_062_friction_above_1_gives_a_warning() -> None:
    assert contact_warnings(0.05) == []
    assert contact_warnings(1.0) == []
    assert contact_warnings(1.5) == [FRICTION_HIGH_WARNING]
    assert "unusually high" in FRICTION_HIGH_WARNING
