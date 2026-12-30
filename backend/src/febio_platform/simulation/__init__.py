"""Simulation: runs of a setup through the solver (spec 010).

A run takes a snapshot of a ready setup and a copy of its mesh, builds a solver-neutral model
description from them (rigid held-stiff parts, interference fit, seating, friction ramp,
ADR-014) and solves it in the solver worker.

Public API (``specs/010-simulation-run/contracts/module-interfaces.md``), filled in by the
pull requests of #45:

- :func:`build_model` and :class:`BuiltModel`: snapshot, mesh and
  :class:`GeometryMeasurements` to a ``solver_adapter.ModelDescription`` with the run's marks,
  automatic changes and metadata (#103); :func:`assign_roles` and :class:`ModelRefused`;
- :func:`measure_geometry`: the section outlines, interferences and axial plays the model
  builder needs, from the CAD kernel; call it only from job handlers (#103);
- :class:`RunSettings`, :class:`SettingsOrigin`, ``DEFAULT_SETTINGS``,
  ``SHARP_CORNER_SETTINGS`` and :func:`user_settings` (REQ-RN-010, REQ-RN-041, REQ-RN-044);
- :func:`register_job_types`: ``simulation_attempt`` on the solver queue, one solve of a
  run's input with its outputs kept (#104, REQ-SR-025);
- later: ``router``, ``remove_orphan_run_files``, ``recover_lost_attempts`` (#105).

Uses ``simulation_setup``, ``geometry``, ``jobs`` and ``solver_adapter`` through their public
surface only. Everything in ``internal/`` is private (ADR-006).
"""

from febio_platform.core.config import Settings
from febio_platform.simulation.internal.attempt_job import register_attempt_job_type
from febio_platform.simulation.internal.measure import measure_geometry
from febio_platform.simulation.internal.model_builder import (
    BuiltModel,
    GeometryMeasurements,
    build_model,
)
from febio_platform.simulation.internal.progress import Progress, progress_at
from febio_platform.simulation.internal.roles import (
    ModelRefused,
    Roles,
    assign_roles,
    travel_direction,
)
from febio_platform.simulation.internal.settings import (
    DEFAULT_SETTINGS,
    SHARP_CORNER_SETTINGS,
    USER_LIMITS,
    SettingsOutOfRange,
    user_settings,
)
from febio_platform.simulation.schemas import Mark, RunSettings, SettingsOrigin, SharpCorner


def register_job_types(settings: Settings, *, solver_queue: str) -> None:
    """Register the simulation job types; ``solver_queue`` is the solver worker's queue,
    named by the composition root (REQ-SR-025)."""
    register_attempt_job_type(settings, queue=solver_queue)


__all__ = [
    "BuiltModel",
    "DEFAULT_SETTINGS",
    "GeometryMeasurements",
    "ModelRefused",
    "Progress",
    "Roles",
    "SHARP_CORNER_SETTINGS",
    "USER_LIMITS",
    "Mark",
    "RunSettings",
    "SettingsOrigin",
    "SettingsOutOfRange",
    "SharpCorner",
    "assign_roles",
    "build_model",
    "measure_geometry",
    "progress_at",
    "register_job_types",
    "travel_direction",
    "user_settings",
]
