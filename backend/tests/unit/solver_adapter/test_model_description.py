"""The solver-neutral model description (spec 010 research R2, R9a)."""

import dataclasses

import pytest

from febio_platform.solver_adapter import (
    DeformablePart,
    ElementBlock,
    LoadCurve,
    Material,
    ModelDescription,
    OutputRequests,
    SolverSettings,
    Step,
)


def _part(nodes: tuple[tuple[float, float, float], ...]) -> DeformablePart:
    return DeformablePart(
        part_id="ring",
        name="O-Ring",
        nodes=nodes,
        elements=(ElementBlock("hex8", ((0, 1, 2, 3, 4, 5, 6, 7),)),),
        material=Material.from_stored("yeoh", 1400.0, {"c10_mpa": 0.39, "bulk_modulus_mpa": 2000}),
    )


NODES = tuple((float(i), float(i % 2), 0.0) for i in range(8))


def _model(nodes: tuple[tuple[float, float, float], ...] = NODES) -> ModelDescription:
    return ModelDescription(
        title="test",
        deformable_parts=(_part(nodes),),
        rigid_parts=(),
        load_curves=(LoadCurve("travel", ((0.0, 0.0), (1.0, 0.0), (2.0, 1.0))),),
        steps=(Step("seat", 1.0, 40, 0.025, 0.025), Step("move", 1.0, 80, 0.0125, 0.0125)),
        settings=SolverSettings(),
        outputs=OutputRequests.default(()),
    )


def test_req_rn_011_model_description_is_frozen_and_ordered() -> None:
    """REQ-RN-011: frozen values; sequences keep their order; equal inputs compare equal."""
    model = _model()
    with pytest.raises(dataclasses.FrozenInstanceError):
        model.title = "changed"  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        model.deformable_parts[0].nodes = ()  # type: ignore[misc]
    assert model.deformable_parts[0].nodes == NODES
    assert model == _model()
    assert model != _model(tuple(reversed(NODES)))
    # parameters are stored sorted, whatever order they came in
    a = Material.from_stored("yeoh", 1400.0, {"c10_mpa": 0.39, "bulk_modulus_mpa": 2000})
    b = Material.from_stored("yeoh", 1400.0, {"bulk_modulus_mpa": 2000, "c10_mpa": 0.39})
    assert a == b
    assert a.parameter("c10_mpa") == 0.39


def test_req_rn_066_output_requests_default() -> None:
    """REQ-RN-066: what every attempt writes for the results feature."""
    outputs = OutputRequests.default(("seat", "mover"))
    assert outputs.node_displacement
    assert outputs.element_stress
    assert outputs.contact_gap
    assert outputs.contact_pressure
    assert outputs.simulation_time
    assert outputs.rigid_reaction_forces == ("seat", "mover")


def test_req_rn_003_model_description_rejects_unknown_element_type() -> None:
    with pytest.raises(ValueError, match="element type"):
        ElementBlock("hex27", ((0,),))  # type: ignore[arg-type]
