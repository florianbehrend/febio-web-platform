"""US5 the readiness rules, on setups built in memory (REQ-SI-080 to REQ-SI-088).

One case per finding code of data-model.md, "Readiness report". The reference case of the
spec is built here from the same values as in data-model.md, "Reference case as data".
"""

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest

from febio_platform.geometry import GeometryFormat
from febio_platform.materials.schemas import (
    LinearElasticParameters,
    MaterialModel,
    MooneyRivlinParameters,
    NeoHookeParameters,
    YeohParameters,
)
from febio_platform.simulation_setup import evaluate_readiness
from febio_platform.simulation_setup.schemas import (
    ContactView,
    Dimensions,
    Finding,
    Fixation,
    Force,
    GeometryImport,
    GeometryInfo,
    ImportStatus,
    LibraryState,
    MaterialAssignment,
    Movement,
    PartView,
    ReadinessReport,
    SetupDetail,
)

NOW = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)

STEEL = MaterialAssignment(
    name="Steel",
    model=MaterialModel.LINEAR_ELASTIC,
    density_kg_m3=7850,
    parameters=LinearElasticParameters(youngs_modulus_mpa=210000, poissons_ratio=0.3),
    library_state=LibraryState.CURRENT,
)
RUBBER = MaterialAssignment(
    name="Rubber 50 Shore A",
    model=MaterialModel.NEO_HOOKE,
    density_kg_m3=1400,
    parameters=NeoHookeParameters(c10_mpa=0.408, bulk_modulus_mpa=40.7),
    estimated_from_shore_a=50,
    library_state=LibraryState.CURRENT,
)
MOONEY = MaterialAssignment(
    name="Rubber, measured",
    model=MaterialModel.MOONEY_RIVLIN,
    density_kg_m3=1400,
    parameters=MooneyRivlinParameters(c10_mpa=0.3, c01_mpa=0.1, bulk_modulus_mpa=40),
    library_state=LibraryState.CURRENT,
)
YEOH = MaterialAssignment(
    name="Rubber, three terms",
    model=MaterialModel.YEOH,
    density_kg_m3=1400,
    parameters=YeohParameters(
        c10_mpa=0.3901, c20_mpa=-0.0048, c30_mpa=0.0015, bulk_modulus_mpa=2000
    ),
    library_state=LibraryState.CURRENT,
)
FIXED = Fixation(x=True, y=True, z=True)
DOWN = Movement(dx_mm=0, dy_mm=-4.0, dz_mm=0)
PUSH = Force(fx_n=0, fy_n=-120.0, fz_n=0)


def part(name: str, material: MaterialAssignment | None = STEEL, **loads: Any) -> PartView:
    """A part as the service would return it.

    ``held_stiff`` is worked out here, so these tests do not cover how the service derives
    it (REQ-SI-057, REQ-SI-058); test_reference_case.py checks that through the API.
    """
    return PartView(
        part_id=uuid.uuid4(),
        body_id=uuid.uuid4(),
        name=name,
        dimensions_mm=Dimensions(x=20, y=4, z=20),
        volume_mm3=500,
        max_mesh_size_mm=0.4,
        held_stiff="fixation" in loads or "movement" in loads,
        material=material,
        **loads,
    )


def contact(a: PartView, b: PartView, friction: float = 0.05) -> ContactView:
    return ContactView(
        contact_id=uuid.uuid4(),
        part_a_id=a.part_id,
        part_b_id=b.part_id,
        friction_coefficient=friction,
        warnings=[],
    )


def setup(
    parts: list[PartView], contacts: list[ContactView] | None = None, with_geometry: bool = True
) -> SetupDetail:
    geometry_id = uuid.uuid4()
    info = GeometryInfo(
        geometry_id=geometry_id,
        original_filename="assembly.step",
        format=GeometryFormat.STEP,
        size_bytes=10,
        uploaded_at=NOW,
        preview_url=f"/api/v1/geometries/{geometry_id}/preview",
    )
    return SetupDetail(
        setup_id=uuid.uuid4(),
        name="O-ring reference",
        geometry=info if with_geometry else None,
        geometry_import=None,
        parts=parts,
        contacts=contacts or [],
        readiness=ReadinessReport(ready=False, findings=[]),
        created_at=NOW,
        updated_at=NOW,
        version=1,
        last_changed_by="Anna Example",
        last_changed_at=NOW,
        owner_display_name="Anna Example",
        owner_is_active=True,
        owned_by_me=True,
        may_change=True,
        may_delete=True,
        may_share=True,
        shared_with=[],
    )


def reference_case(friction: float = 0.05) -> SetupDetail:
    housing = part("Housing", STEEL, movement=DOWN)
    seating = part("Seating", STEEL, fixation=FIXED)
    ring = part("O-Ring", RUBBER)
    return setup(
        [housing, seating, ring],
        [contact(ring, housing, friction), contact(ring, seating, friction)],
    )


def codes(report: ReadinessReport) -> list[str]:
    return [finding.code.value for finding in report.findings]


def only(report: ReadinessReport, code: str) -> list[Finding]:
    return [finding for finding in report.findings if finding.code == code]


@pytest.mark.parametrize("friction", [0.05, 0.01])
def test_req_si_081_the_reference_case_is_ready_without_findings(friction: float) -> None:
    assert evaluate_readiness(reference_case(friction)) == ReadinessReport(ready=True, findings=[])


def test_req_si_081_a_setup_without_geometry_reports_only_that() -> None:
    report = evaluate_readiness(setup([], with_geometry=False))
    assert report.ready is False
    [finding] = report.findings
    assert (finding.code, finding.severity, finding.step, finding.part_id) == (
        "geometry_missing",
        "blocking",
        "geometry",
        None,
    )


def replacement(status: ImportStatus) -> GeometryImport:
    """An upload that has not been taken over, as ``SetupDetail.geometry_import``."""
    return GeometryImport(
        geometry_id=uuid.uuid4(),
        original_filename="assembly-v2.step",
        format=GeometryFormat.STEP,
        status=status,
        error_message="The file has no solid." if status is ImportStatus.FAILED else None,
        uploaded_at=NOW,
    )


def test_req_si_081_a_replacement_that_is_still_processing_makes_a_ready_setup_not_ready() -> None:
    case = reference_case().model_copy(
        update={"geometry_import": replacement(ImportStatus.PROCESSING)}
    )
    report = evaluate_readiness(case)
    assert report.ready is False
    [finding] = report.findings
    assert (finding.code, finding.severity, finding.step, finding.part_id) == (
        "geometry_processing",
        "blocking",
        "geometry",
        None,
    )
    assert finding.message == (
        "assembly-v2.step is still being processed. The parts may change when it is finished."
    )


def test_req_si_082_a_processing_replacement_stands_before_the_other_findings() -> None:
    housing = part("Housing", None, movement=DOWN)
    seating = part("Seating", STEEL)
    case = setup([housing, seating]).model_copy(
        update={"geometry_import": replacement(ImportStatus.PROCESSING)}
    )
    assert codes(evaluate_readiness(case)) == [
        "geometry_processing",
        "material_missing",
        "fixation_missing",
        "contacts_missing",
        "part_unused",
    ]


def test_req_si_081_a_failed_replacement_does_not_change_the_report() -> None:
    # The geometry in use stays as it is (REQ-SI-029).
    case = reference_case().model_copy(update={"geometry_import": replacement(ImportStatus.FAILED)})
    assert evaluate_readiness(case) == ReadinessReport(ready=True, findings=[])


def test_req_si_082_a_first_upload_that_is_processing_reports_only_the_missing_geometry() -> None:
    case = setup([], with_geometry=False).model_copy(
        update={"geometry_import": replacement(ImportStatus.PROCESSING)}
    )
    assert codes(evaluate_readiness(case)) == ["geometry_missing"]


def test_req_si_082_one_blocking_finding_for_each_part_without_a_material() -> None:
    case = reference_case()
    housing, seating, ring = case.parts
    case = case.model_copy(
        update={
            "parts": [
                housing.model_copy(update={"material": None}),
                seating,
                ring.model_copy(update={"material": None}),
            ]
        }
    )
    report = evaluate_readiness(case)
    assert report.ready is False
    assert codes(report) == ["material_missing", "material_missing"]
    first, second = report.findings
    assert (first.part_id, first.message) == (housing.part_id, "Housing has no material.")
    assert (second.part_id, second.message) == (ring.part_id, "O-Ring has no material.")
    assert {first.severity, second.severity} == {"blocking"}
    assert {first.step, second.step} == {"materials"}


def test_req_si_082_a_held_stiff_part_also_needs_a_material() -> None:
    case = reference_case()
    housing, seating, ring = case.parts
    assert housing.held_stiff
    case = case.model_copy(
        update={"parts": [housing.model_copy(update={"material": None}), seating, ring]}
    )
    [finding] = evaluate_readiness(case).findings
    assert (finding.code, finding.part_id) == ("material_missing", housing.part_id)


def test_req_si_081_no_fixation_is_blocking() -> None:
    housing, ring = part("Housing", movement=DOWN), part("O-Ring", RUBBER)
    report = evaluate_readiness(setup([housing, ring], [contact(ring, housing)]))
    assert report.ready is False
    [finding] = report.findings
    assert (finding.code, finding.severity, finding.step, finding.part_id) == (
        "fixation_missing",
        "blocking",
        "loads",
        None,
    )


@pytest.mark.parametrize("drive", [{"movement": DOWN}, {"force": PUSH}])
def test_req_si_081_a_movement_or_a_force_is_enough_to_drive(drive: dict[str, Any]) -> None:
    seating, ring = part("Seating", fixation=FIXED), part("O-Ring", RUBBER)
    housing = part("Housing", **drive)
    contacts = [contact(ring, housing), contact(ring, seating)]
    assert evaluate_readiness(setup([housing, seating, ring], contacts)).ready is True

    still = part("Housing")
    report = evaluate_readiness(
        setup([still, seating, ring], [contact(ring, still), contact(ring, seating)])
    )
    assert report.ready is False
    [finding] = report.findings
    assert (finding.code, finding.severity, finding.step, finding.part_id) == (
        "drive_missing",
        "blocking",
        "loads",
        None,
    )


def test_req_si_081_every_part_held_stiff_is_blocking() -> None:
    housing, seating = part("Housing", movement=DOWN), part("Seating", fixation=FIXED)
    report = evaluate_readiness(setup([housing, seating], [contact(housing, seating)]))
    assert report.ready is False
    [finding] = report.findings
    assert (finding.code, finding.severity, finding.step, finding.part_id) == (
        "no_deformable_part",
        "blocking",
        "loads",
        None,
    )


def test_req_si_081_a_part_with_only_a_force_is_not_held_stiff() -> None:
    seating, pushed = part("Seating", fixation=FIXED), part("O-Ring", RUBBER, force=PUSH)
    report = evaluate_readiness(setup([seating, pushed], [contact(seating, pushed)]))
    assert report == ReadinessReport(ready=True, findings=[])


def test_req_si_083_several_parts_without_a_contact_is_a_warning_only() -> None:
    case = reference_case().model_copy(update={"contacts": []})
    report = evaluate_readiness(case)
    assert report.ready is True  # a warning never makes the setup "not ready"
    assert codes(report) == ["contacts_missing", "part_unused"]
    finding = report.findings[0]
    assert (finding.severity, finding.step, finding.part_id) == ("warning", "interactions", None)


def test_req_si_083_one_part_needs_no_contact() -> None:
    alone = part("Block", RUBBER, force=PUSH)
    report = evaluate_readiness(setup([alone]))
    assert "contacts_missing" not in codes(report)


def test_req_si_084_a_part_with_no_input_at_all_is_named() -> None:
    case = reference_case()
    spare = part("Spare ring", RUBBER)
    report = evaluate_readiness(case.model_copy(update={"parts": [*case.parts, spare]}))
    assert report.ready is True
    [finding] = report.findings
    assert (finding.code, finding.severity, finding.part_id) == (
        "part_unused",
        "warning",
        spare.part_id,
    )
    assert finding.message.startswith("Spare ring ")
    assert finding.step == "loads"


@pytest.mark.parametrize(
    ("material", "warned"), [(RUBBER, True), (MOONEY, True), (YEOH, True), (STEEL, False)]
)
@pytest.mark.parametrize("held", [{"fixation": FIXED}, {"movement": DOWN}])
def test_req_si_088_rubber_that_is_held_stiff_is_a_warning(
    material: MaterialAssignment, warned: bool, held: dict[str, Any]
) -> None:
    case = reference_case()
    extra = part("Gasket", material, **held)
    report = evaluate_readiness(case.model_copy(update={"parts": [*case.parts, extra]}))
    assert report.ready is True
    found = only(report, "rubber_held_stiff")
    assert len(found) == (1 if warned else 0)
    if warned:
        assert (found[0].severity, found[0].part_id) == ("warning", extra.part_id)
        assert found[0].message.startswith("Gasket ")
        assert "not deform" in found[0].message


def test_req_si_088_rubber_with_only_a_force_is_not_warned() -> None:
    case = reference_case()
    extra = part("Gasket", RUBBER, force=PUSH)
    report = evaluate_readiness(case.model_copy(update={"parts": [*case.parts, extra]}))
    assert only(report, "rubber_held_stiff") == []


UNSTABLE = YEOH.model_copy(
    update={
        "name": "Rubber, fitted",
        "parameters": YeohParameters(c10_mpa=0.39, c20_mpa=-5, c30_mpa=-5, bulk_modulus_mpa=0.001),
    }
)


def test_req_si_089_a_material_with_warnings_is_reported_for_its_part() -> None:
    """One finding per warning of REQ-SI-108, on the copy the part holds; the setup stays ready."""
    case = reference_case()
    housing, seating, ring = case.parts
    ring = ring.model_copy(update={"material": UNSTABLE})
    report = evaluate_readiness(case.model_copy(update={"parts": [housing, seating, ring]}))
    assert report.ready is True
    stiffness, bulk = report.findings
    for finding in (stiffness, bulk):
        assert (finding.code, finding.severity, finding.step) == (
            "material_warning",
            "warning",
            "materials",
        )
        assert finding.part_id == ring.part_id
        assert finding.message.startswith("O-Ring (Rubber, fitted): ")
    assert "loses its stiffness" in stiffness.message
    assert "bulk modulus" in bulk.message


@pytest.mark.parametrize("material", [STEEL, RUBBER, MOONEY, YEOH], ids=lambda m: m.model.value)
def test_req_si_089_materials_without_warnings_are_not_reported(
    material: MaterialAssignment,
) -> None:
    case = reference_case()
    housing, seating, ring = case.parts
    ring = ring.model_copy(update={"material": material})
    report = evaluate_readiness(case.model_copy(update={"parts": [housing, seating, ring]}))
    assert only(report, "material_warning") == []


def test_req_si_062_friction_above_one_is_a_warning_naming_both_parts() -> None:
    case = reference_case()
    housing, _, ring = case.parts
    high = case.contacts[0].model_copy(update={"friction_coefficient": 1.5})
    report = evaluate_readiness(case.model_copy(update={"contacts": [high, case.contacts[1]]}))
    assert report.ready is True
    [finding] = report.findings
    assert (finding.code, finding.severity, finding.step) == (
        "friction_high",
        "warning",
        "interactions",
    )
    assert ring.name in finding.message and housing.name in finding.message
    # The finding names its contact, so a client need not read the message (REQ-SI-087).
    assert (finding.contact_id, finding.part_id) == (high.contact_id, None)

    exactly_one = case.contacts[0].model_copy(update={"friction_coefficient": 1.0})
    report = evaluate_readiness(
        case.model_copy(update={"contacts": [exactly_one, case.contacts[1]]})
    )
    assert report.findings == []


def tiny(name: str, largest_mm: float) -> PartView:
    """A part whose largest dimension is ``largest_mm``, with the default mesh size it keeps."""
    return part(name, STEEL).model_copy(
        update={
            "dimensions_mm": Dimensions(x=largest_mm / 2, y=largest_mm, z=largest_mm / 4),
            "max_mesh_size_mm": 0.01,
        }
    )


def test_req_si_073_a_part_smaller_than_the_smallest_mesh_size_is_a_warning() -> None:
    case = reference_case()
    chip = tiny("Chip", 0.004)
    contacts = [*case.contacts, contact(chip, case.parts[0])]
    report = evaluate_readiness(
        case.model_copy(update={"parts": [*case.parts, chip], "contacts": contacts})
    )
    # A warning only: the setup stays ready (issue 129).
    assert report.ready is True
    [finding] = report.findings
    assert (finding.code, finding.severity, finding.step) == (
        "part_below_min_mesh_size",
        "warning",
        "mesh",
    )
    assert (finding.part_id, finding.contact_id) == (chip.part_id, None)
    assert "Chip" in finding.message and "0.01 mm" in finding.message


@pytest.mark.parametrize("largest_mm", [0.01, 0.0101, 5.0])
def test_req_si_073_a_part_of_at_least_the_smallest_mesh_size_is_not_warned(
    largest_mm: float,
) -> None:
    """At exactly 0.01 mm the one allowed size fits the part (REQ-SI-072)."""
    case = reference_case()
    speck = tiny("Speck", largest_mm)
    contacts = [*case.contacts, contact(speck, case.parts[0])]
    report = evaluate_readiness(
        case.model_copy(update={"parts": [*case.parts, speck], "contacts": contacts})
    )
    assert only(report, "part_below_min_mesh_size") == []


def test_req_si_073_one_warning_for_each_part_that_is_too_small_in_part_order() -> None:
    case = reference_case()
    first, second = tiny("Chip A", 0.002), tiny("Chip B", 0.009)
    report = evaluate_readiness(case.model_copy(update={"parts": [first, *case.parts, second]}))
    found = only(report, "part_below_min_mesh_size")
    assert [f.part_id for f in found] == [first.part_id, second.part_id]
    # After every other warning (data-model.md, "Readiness report").
    assert codes(report)[-2:] == ["part_below_min_mesh_size"] * 2


def test_req_si_080_every_finding_has_code_severity_message_and_step() -> None:
    report = evaluate_readiness(setup([part("Housing", None), part("O-Ring", None)]))
    assert report.findings
    for finding in report.findings:
        assert finding.code and finding.severity in ("blocking", "warning")
        assert finding.step in ("geometry", "materials", "loads", "interactions", "mesh")
        assert finding.message.endswith(".") and finding.message[0].isupper()


def test_req_si_080_findings_are_ordered_blocking_first_then_by_part_order() -> None:
    """What quickstart Scenario 4 expects right after an import."""
    parts = [part("Housing", None), part("Seating", None), part("O-Ring", None)]
    report = evaluate_readiness(setup(parts))
    assert report.ready is False
    assert codes(report) == [
        "material_missing",
        "material_missing",
        "material_missing",
        "fixation_missing",
        "drive_missing",
        "contacts_missing",
        "part_unused",
        "part_unused",
        "part_unused",
    ]
    assert [finding.severity.value for finding in report.findings] == [
        *["blocking"] * 5,
        *["warning"] * 4,
    ]
    for code in ("material_missing", "part_unused"):
        assert [f.part_id for f in only(report, code)] == [p.part_id for p in parts]
        assert [f.contact_id for f in only(report, code)] == [None] * 3


def test_req_si_080_warnings_are_ordered_by_rule_then_by_part_and_contact_order() -> None:
    """Every warning that can occur together (``contacts_missing`` excludes ``friction_high``)."""
    case = reference_case()
    gasket = part("Gasket", UNSTABLE, fixation=FIXED)
    spare = part("Spare", STEEL)
    high = [
        case.contacts[0].model_copy(update={"friction_coefficient": 1.5}),
        case.contacts[1].model_copy(update={"friction_coefficient": 2.0}),
    ]
    report = evaluate_readiness(
        case.model_copy(update={"parts": [spare, *case.parts, gasket], "contacts": high})
    )
    assert report.ready is True
    assert [(f.code.value, f.part_id, f.contact_id) for f in report.findings] == [
        ("part_unused", spare.part_id, None),
        ("rubber_held_stiff", gasket.part_id, None),
        ("friction_high", None, high[0].contact_id),
        ("friction_high", None, high[1].contact_id),
        ("material_warning", gasket.part_id, None),
        ("material_warning", gasket.part_id, None),
    ]


def test_req_si_081_ready_exactly_when_nothing_is_blocking() -> None:
    cases = [
        (reference_case(), True),
        (reference_case().model_copy(update={"contacts": []}), True),  # warnings only
        (setup([part("Housing", None)]), False),
        (setup([], with_geometry=False), False),
    ]
    for case, ready in cases:
        assert evaluate_readiness(case).ready is ready


def _built_from_scratch() -> SetupDetail:
    """The same setup with the same IDs each time, in new objects."""
    ids = iter(uuid.UUID(int=n) for n in range(1, 20))
    parts = [
        PartView(
            part_id=next(ids),
            body_id=next(ids),
            name=name,
            dimensions_mm=Dimensions(x=20, y=4, z=20),
            volume_mm3=500,
            max_mesh_size_mm=0.4,
            held_stiff=fixation is not None,
            material=None if material is None else material.model_copy(deep=True),
            fixation=fixation,
        )
        for name, material, fixation in [
            ("Housing", None, None),
            ("O-Ring", RUBBER, Fixation(x=True, y=True, z=True)),
            ("Seating", STEEL, None),
        ]
    ]
    contacts = [
        ContactView(
            contact_id=next(ids),
            part_a_id=parts[1].part_id,
            part_b_id=parts[2].part_id,
            friction_coefficient=1.5,
            warnings=[],
        )
    ]
    return setup(parts, contacts).model_copy(update={"setup_id": next(ids)})


def test_req_si_085_the_same_setup_always_gives_the_same_report() -> None:
    first, second = _built_from_scratch(), _built_from_scratch()
    assert first.parts[0] is not second.parts[0]
    report = evaluate_readiness(first)
    assert report == evaluate_readiness(second)
    assert codes(report) == [
        "material_missing",
        "drive_missing",
        "part_unused",
        "rubber_held_stiff",
        "friction_high",
    ]
    assert evaluate_readiness(first) == report  # and again on the same object
