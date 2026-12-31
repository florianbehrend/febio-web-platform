"""Simulation setup: what a designer enters so that a model is ready for simulation (spec 003).

Public API (``specs/003-simulation-input-setup/contracts/module-interfaces.md``):

- :func:`get_setup` returns the full view of a setup (parts with material, loads and mesh
  size, contacts, import state, readiness, owner); ``viewer`` is the signed-in account and
  decides only what they may do with it (spec 011, REQ-GR-060);
- :func:`may_start_runs` is the rule for runs: the owner and the members of the groups the
  setup is shared with (REQ-GR-090);
- :func:`share_as_administrator`, :func:`unshare_as_administrator` and
  :func:`setups_shared_with` serve the ``groups`` command (REQ-GR-100, REQ-GR-102);
- :func:`transfer_setups` gives setups another owner inside the caller's transaction; the
  ownership transfer command and ``administration`` call it (spec 006, REQ-OW-040; spec 013,
  REQ-AD-030). For the administrator's transfer: :func:`count_setups` (preview),
  :func:`setup_owner_counts` (overview) and :func:`setup_owner_state` (the check that the
  owner of one setup is deactivated or missing);
- :func:`evaluate_readiness` is the deterministic readiness check; a later feature that
  runs a simulation reads ``get_setup(...).readiness`` before it submits a run (a setup is
  not ready while a replacement geometry is processing, REQ-SI-081);
- :func:`register_job_types` registers ``geometry_import``, ``mesh_generation`` and
  ``geometry_revolution_analysis``; the composition root calls it in the API and in the worker;
- :func:`submit_missing_revolution_analyses` starts analysis for ready geometries whose
  stored revolution result is still missing (called when a worker starts);
- :func:`reconcile_pending_mesh_generations` records failed pending mesh jobs (worker start);
- :func:`snapshot_setup`, :func:`copy_mesh` and :func:`load_mesh_part` give a run what it
  copies at its start (spec 010, REQ-RN-030): the setup's inputs with material values, and
  the mesh files with :class:`MeshInfo`; ``copy_mesh`` raises :class:`MeshNotReady`;
  :func:`snapshot_and_copy_mesh` takes both under one setup lock;
- ``router`` serves ``/api/v1/setups…`` (setups, duplicate, readiness, geometry upload,
  parts, materials of parts, loads, contacts); ``UPLOAD_PATH_PATTERN`` and
  :func:`upload_too_large_detail` let the composition root limit the upload's request body.

Parts with a fixation or a movement are "held stiff" (research R13). Material copies are
stored as E/ν (linear elastic), C10/C01/K (Neo-Hooke, Mooney-Rivlin) or C10/C20/C30/K (Yeoh)
in MPa and density in kg/m³, and must be converted for the solver (research R11).

Uses ``geometry``, ``materials``, ``jobs`` and ``groups`` through their public surface only.
Everything in ``internal/`` is private (ADR-006).
"""

from febio_platform.simulation_setup.internal.analysis_job import (
    submit_missing_revolution_analyses,
)
from febio_platform.simulation_setup.internal.errors import SetupNotFound, ShareNeedsOwner
from febio_platform.simulation_setup.internal.mesh_job import register_job_types
from febio_platform.simulation_setup.internal.mesh_service import (
    reconcile_pending_mesh_generations,
)
from febio_platform.simulation_setup.internal.readiness import evaluate_readiness
from febio_platform.simulation_setup.internal.service import (
    count_setups,
    get_setup,
    may_start_runs,
    setup_owner_counts,
    setup_owner_state,
    setups_shared_with,
    share_as_administrator,
    transfer_setups,
    unshare_as_administrator,
)
from febio_platform.simulation_setup.internal.snapshot import (
    MeshNotReady,
    copy_mesh,
    load_mesh_part,
    snapshot_and_copy_mesh,
    snapshot_setup,
)
from febio_platform.simulation_setup.router import (
    UPLOAD_PATH_PATTERN,
    router,
    upload_too_large_detail,
)
from febio_platform.simulation_setup.schemas import (
    ContactSnapshot,
    MaterialValues,
    MeshInfo,
    MeshPart,
    MeshPartInfo,
    PartSnapshot,
    SetupSnapshot,
)

__all__ = [
    "UPLOAD_PATH_PATTERN",
    "ContactSnapshot",
    "MaterialValues",
    "MeshInfo",
    "MeshNotReady",
    "MeshPart",
    "MeshPartInfo",
    "PartSnapshot",
    "SetupNotFound",
    "SetupSnapshot",
    "ShareNeedsOwner",
    "copy_mesh",
    "load_mesh_part",
    "snapshot_and_copy_mesh",
    "snapshot_setup",
    "evaluate_readiness",
    "get_setup",
    "may_start_runs",
    "register_job_types",
    "reconcile_pending_mesh_generations",
    "submit_missing_revolution_analyses",
    "router",
    "transfer_setups",
    "count_setups",
    "setup_owner_counts",
    "setup_owner_state",
    "setups_shared_with",
    "share_as_administrator",
    "unshare_as_administrator",
    "upload_too_large_detail",
]
