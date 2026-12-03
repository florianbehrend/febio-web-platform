"""Deterministic readiness check (REQ-SI-080 to REQ-SI-088, research R15).

Only the geometry rule exists so far; the rules for materials, loads and contacts are added
with their user stories.
"""

from febio_platform.simulation_setup.schemas import (
    Finding,
    FindingCode,
    ReadinessReport,
    SetupDetail,
    Severity,
    Step,
)


def evaluate_readiness(setup: SetupDetail) -> ReadinessReport:
    """Pure function of the setup: the same setup always gives the same report (REQ-SI-085)."""
    findings: list[Finding] = []
    if setup.geometry is None:
        findings.append(
            Finding(
                code=FindingCode.GEOMETRY_MISSING,
                severity=Severity.BLOCKING,
                message="Upload a geometry file.",
                step=Step.GEOMETRY,
            )
        )
    ready = not any(finding.severity is Severity.BLOCKING for finding in findings)
    return ReadinessReport(ready=ready, findings=findings)
