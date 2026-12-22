"""Deterministic readiness check (REQ-SI-080 to REQ-SI-089, REQ-SI-073, research R15).

One small rule per finding code of data-model.md, "Readiness report". The rules read only
the setup they are given, so the same setup always gives the same report (REQ-SI-085).
"""

from collections.abc import Callable, Iterator
from uuid import UUID

from febio_platform.materials import material_warnings
from febio_platform.materials.schemas import MaterialModel
from febio_platform.simulation_setup.internal.loads import friction_is_high
from febio_platform.simulation_setup.internal.mesh_defaults import MIN_MESH_SIZE_MM
from febio_platform.simulation_setup.schemas import (
    ContactView,
    Finding,
    FindingCode,
    ImportStatus,
    PartView,
    ReadinessReport,
    SetupDetail,
    Severity,
    Step,
)

_RUBBER_MODELS = (MaterialModel.NEO_HOOKE, MaterialModel.MOONEY_RIVLIN, MaterialModel.YEOH)


def _finding(
    code: FindingCode,
    severity: Severity,
    message: str,
    step: Step,
    part: PartView | None = None,
    contact: ContactView | None = None,
) -> Finding:
    return Finding(
        code=code,
        severity=severity,
        message=message,
        step=step,
        part_id=None if part is None else part.part_id,
        contact_id=None if contact is None else contact.contact_id,
    )


def _geometry_processing(setup: SetupDetail) -> Iterator[Finding]:
    """A replacement upload may change the parts when it is taken over (REQ-SI-081).

    A failed replacement does not block: the geometry in use stays as it is (REQ-SI-029).
    """
    pending = setup.geometry_import
    if pending is not None and pending.status is ImportStatus.PROCESSING:
        yield _finding(
            FindingCode.GEOMETRY_PROCESSING,
            Severity.BLOCKING,
            f"{pending.original_filename} is still being processed. The parts may change "
            "when it is finished.",
            Step.GEOMETRY,
        )


def _material_missing(setup: SetupDetail) -> Iterator[Finding]:
    """Every part needs a material, also a part that is held stiff (REQ-SI-081, REQ-SI-082)."""
    for part in setup.parts:
        if part.material is None:
            yield _finding(
                FindingCode.MATERIAL_MISSING,
                Severity.BLOCKING,
                f"{part.name} has no material.",
                Step.MATERIALS,
                part,
            )


def _fixation_missing(setup: SetupDetail) -> Iterator[Finding]:
    if not any(part.fixation is not None for part in setup.parts):
        yield _finding(
            FindingCode.FIXATION_MISSING,
            Severity.BLOCKING,
            "No part is fixed. Fix at least one part in at least one direction.",
            Step.LOADS,
        )


def _drive_missing(setup: SetupDetail) -> Iterator[Finding]:
    if not any(part.movement is not None or part.force is not None for part in setup.parts):
        yield _finding(
            FindingCode.DRIVE_MISSING,
            Severity.BLOCKING,
            "Nothing moves or loads the model. Give at least one part a movement or a force.",
            Step.LOADS,
        )


def _no_deformable_part(setup: SetupDetail) -> Iterator[Finding]:
    if setup.parts and all(part.held_stiff for part in setup.parts):
        yield _finding(
            FindingCode.NO_DEFORMABLE_PART,
            Severity.BLOCKING,
            "Every part is held stiff, so nothing can deform. Leave at least one part "
            "without a fixation and without a movement.",
            Step.LOADS,
        )


def _contacts_missing(setup: SetupDetail) -> Iterator[Finding]:
    if len(setup.parts) > 1 and not setup.contacts:
        yield _finding(
            FindingCode.CONTACTS_MISSING,
            Severity.WARNING,
            "No contact is defined. Parts without a contact pass through each other in the "
            "simulation.",
            Step.INTERACTIONS,
        )


def _part_unused(setup: SetupDetail) -> Iterator[Finding]:
    in_contact: set[UUID] = set()
    for contact in setup.contacts:
        in_contact.update((contact.part_a_id, contact.part_b_id))
    for part in setup.parts:
        has_load = part.fixation is not None or part.movement is not None or part.force is not None
        if not has_load and part.part_id not in in_contact:
            yield _finding(
                FindingCode.PART_UNUSED,
                Severity.WARNING,
                f"{part.name} has no fixation, movement, force or contact.",
                Step.LOADS,
                part,
            )


def _rubber_held_stiff(setup: SetupDetail) -> Iterator[Finding]:
    for part in setup.parts:
        if part.held_stiff and part.material is not None and part.material.model in _RUBBER_MODELS:
            yield _finding(
                FindingCode.RUBBER_HELD_STIFF,
                Severity.WARNING,
                f"{part.name} has a rubber material but is held stiff, so it will not deform.",
                Step.LOADS,
                part,
            )


def _friction_high(setup: SetupDetail) -> Iterator[Finding]:
    names = {part.part_id: part.name for part in setup.parts}
    for contact in setup.contacts:
        if friction_is_high(contact.friction_coefficient):
            a = names.get(contact.part_a_id, "a part")
            b = names.get(contact.part_b_id, "a part")
            yield _finding(
                FindingCode.FRICTION_HIGH,
                Severity.WARNING,
                f"The contact between {a} and {b} has a coefficient of friction of "
                f"{contact.friction_coefficient:g}, which is unusually high.",
                Step.INTERACTIONS,
                contact=contact,
            )


def _material_warning(setup: SetupDetail) -> Iterator[Finding]:
    """The warnings of the copy a part holds, not of the library material (REQ-SI-089)."""
    for part in setup.parts:
        if part.material is None:
            continue
        for warning in material_warnings(part.material.parameters):
            yield _finding(
                FindingCode.MATERIAL_WARNING,
                Severity.WARNING,
                f"{part.name} ({part.material.name}): {warning}",
                Step.MATERIALS,
                part,
            )


def _part_below_min_mesh_size(setup: SetupDetail) -> Iterator[Finding]:
    """No mesh size fits such a part: it keeps 0.01 mm, more than its own size (REQ-SI-073)."""
    for part in setup.parts:
        size = part.dimensions_mm
        if max(size.x, size.y, size.z) < MIN_MESH_SIZE_MM:
            yield _finding(
                FindingCode.PART_BELOW_MIN_MESH_SIZE,
                Severity.WARNING,
                f"{part.name} is smaller than {MIN_MESH_SIZE_MM:g} mm, the smallest mesh size, "
                "so its mesh size is larger than the part. Check that it belongs to the model.",
                Step.MESH,
                part,
            )


#: In the order of the report: blocking rules first, then warnings (REQ-SI-080).
_RULES: tuple[Callable[[SetupDetail], Iterator[Finding]], ...] = (
    _geometry_processing,
    _material_missing,
    _fixation_missing,
    _drive_missing,
    _no_deformable_part,
    _contacts_missing,
    _part_unused,
    _rubber_held_stiff,
    _friction_high,
    _material_warning,
    _part_below_min_mesh_size,
)


def evaluate_readiness(setup: SetupDetail) -> ReadinessReport:
    """Pure function of the setup: the same setup always gives the same report (REQ-SI-085).

    Without a geometry there are no parts, so only the missing geometry is reported: the
    other conditions cannot be met before a file is uploaded. That also holds while the
    first upload is processing.
    """
    if setup.geometry is None:
        findings = [
            _finding(
                FindingCode.GEOMETRY_MISSING,
                Severity.BLOCKING,
                "Upload a geometry file.",
                Step.GEOMETRY,
            )
        ]
    else:
        findings = [finding for rule in _RULES for finding in rule(setup)]
    ready = not any(finding.severity is Severity.BLOCKING for finding in findings)
    return ReadinessReport(ready=ready, findings=findings)
