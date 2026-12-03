"""Simulation setup: what a designer enters so that a model is ready for simulation (spec 003).

Public API (``specs/003-simulation-input-setup/contracts/module-interfaces.md``):

- :func:`get_setup` returns the full view of a setup (parts, import state, readiness);
- :func:`evaluate_readiness` is the deterministic readiness check;
- :func:`register_job_types` registers the ``geometry_import`` job; the composition root
  calls it in the API and in the worker;
- ``router`` serves ``/api/v1/setups…``; ``UPLOAD_PATH_PATTERN`` and
  :func:`upload_too_large_detail` let the composition root limit the upload's request body.

Uses ``geometry`` and ``jobs`` through their public surface only. Everything in ``internal/``
is private (ADR-006).
"""

from febio_platform.simulation_setup.internal.errors import SetupNotFound
from febio_platform.simulation_setup.internal.import_job import register_job_types
from febio_platform.simulation_setup.internal.readiness import evaluate_readiness
from febio_platform.simulation_setup.internal.service import get_setup
from febio_platform.simulation_setup.router import (
    UPLOAD_PATH_PATTERN,
    router,
    upload_too_large_detail,
)

__all__ = [
    "UPLOAD_PATH_PATTERN",
    "SetupNotFound",
    "evaluate_readiness",
    "get_setup",
    "register_job_types",
    "router",
    "upload_too_large_detail",
]
