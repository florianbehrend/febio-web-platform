"""Deterministic readiness check (REQ-SI-080 to REQ-SI-088, research R15).

One small rule per finding code of data-model.md, "Readiness report". The rules read only
the setup they are given, so the same setup always gives the same report (REQ-SI-085).
"""

from collections.abc import Callable, Iterator
from uuid import UUID

from febio_platform.materials.schemas import MaterialModel
from febio_platform.simulation_setup.schemas import (
    Finding,
    FindingCode,
    PartView,
    ReadinessReport,
    SetupDetail,
    Severity,
    Step,
)

_RUBBER_MODELS = (MaterialModel.NEO_HOOKE, MaterialModel.MOONEY_RIVLIN)
#: Above this a coefficient of friction is reported as unusually high (REQ-SI-062).
FRICTION_HIGH_ABOVE = 1.0


def _blocking(code: FindingCode, message: str, step: Step, part: PartView | None = None) -> Finding:
    return Finding(
        code=code,
        severity=Severity.BLOCKING,
        message=message,
        step=step,
        part_id=None if part is None else part.part_id,
    )


def _warning(code: FindingCode, message: str, step: Step, part: PartView | None = None) -> Finding:
    return Finding(
        code=code,
        severity=Severity.WARNING,
        message=message,
        step=step,
        part_id=None if part is None else part.part_id,
    )


def _material_missing(setup: SetupDetail) -> Iterator[Finding]:
    """Every part needs a material, also a part that is held stiff (REQ-SI-081, REQ-SI-082)."""
    for part in setup.parts:
        if part.material is None:
            yield _blocking(
                FindingCode.MATERIAL_MISSING, f"{part.name} has no material.", Step.MATERIALS, part
            )


def _fixation_missing(setup: SetupDetail) -> Iterator[Finding]:
    if not any(part.fixation is not None for part in setup.parts):
        yield _blocking(
            FindingCode.FIXATION_MISSING,
            "No part is fixed. Fix at least one part in at least one direction.",
            Step.LOADS,
        )


def _drive_missing(setup: SetupDetail) -> Iterator[Finding]:
    if not any(part.movement is not None or part.force is not None for part in setup.parts):
        yield _blocking(
            FindingCode.DRIVE_MISSING,
            "Nothing moves or loads the model. Give at least one part a movement or a force.",
            Step.LOADS,
        )


def _no_deformable_part(setup: SetupDetail) -> Iterator[Finding]:
    if setup.parts and all(part.held_stiff for part in setup.parts):
        yield _blocking(
            FindingCode.NO_DEFORMABLE_PART,
            "Every part is held stiff, so nothing can deform. Leave at least one part "
            "without a fixation and without a movement.",
            Step.LOADS,
        )


def _contacts_missing(setup: SetupDetail) -> Iterator[Finding]:
    if len(setup.parts) > 1 and not setup.contacts:
        yield _warning(
            FindingCode.CONTACTS_MISSING,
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
            yield _warning(
                FindingCode.PART_UNUSED,
                f"{part.name} has no fixation, movement, force or contact.",
                Step.LOADS,
                part,
            )


def _rubber_held_stiff(setup: SetupDetail) -> Iterator[Finding]:
    for part in setup.parts:
        if part.held_stiff and part.material is not None and part.material.model in _RUBBER_MODELS:
            yield _warning(
                FindingCode.RUBBER_HELD_STIFF,
                f"{part.name} has a rubber material but is held stiff, so it will not deform.",
                Step.LOADS,
                part,
            )


def _friction_high(setup: SetupDetail) -> Iterator[Finding]:
    names = {part.part_id: part.name for part in setup.parts}
    for contact in setup.contacts:
        if contact.friction_coefficient > FRICTION_HIGH_ABOVE:
            a = names.get(contact.part_a_id, "a part")
            b = names.get(contact.part_b_id, "a part")
            yield _warning(
                FindingCode.FRICTION_HIGH,
                f"The contact between {a} and {b} has a coefficient of friction of "
                f"{contact.friction_coefficient:g}, which is unusually high.",
                Step.INTERACTIONS,
            )


#: In the order of the report: blocking rules first, then warnings (REQ-SI-080).
_RULES: tuple[Callable[[SetupDetail], Iterator[Finding]], ...] = (
    _material_missing,
    _fixation_missing,
    _drive_missing,
    _no_deformable_part,
    _contacts_missing,
    _part_unused,
    _rubber_held_stiff,
    _friction_high,
)


def evaluate_readiness(setup: SetupDetail) -> ReadinessReport:
    """Pure function of the setup: the same setup always gives the same report (REQ-SI-085).

    Without a geometry there are no parts, so only the missing geometry is reported: the
    other conditions cannot be met before a file is uploaded.
    """
    if setup.geometry is None:
        findings = [
            _blocking(FindingCode.GEOMETRY_MISSING, "Upload a geometry file.", Step.GEOMETRY)
        ]
    else:
        findings = [finding for rule in _RULES for finding in rule(setup)]
    ready = not any(finding.severity is Severity.BLOCKING for finding in findings)
    return ReadinessReport(ready=ready, findings=findings)
