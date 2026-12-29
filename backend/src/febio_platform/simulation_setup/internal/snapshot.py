"""What a run copies at its start: the setup's inputs and its mesh (spec 010, REQ-RN-030).

``snapshot_setup`` resolves each part's material to its values, so a later change in the
library does not change a run (spec 006). ``copy_mesh`` copies the mesh files of spec 009
unchanged, under the setup row lock, so a mesh generation that finishes meanwhile cannot
swap the files half-way. ``load_mesh_part`` reads one copied file back.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from febio_platform.core.db import session_scope
from febio_platform.geometry import Axis
from febio_platform.simulation_setup.internal import mesh_repository as mesh_repo
from febio_platform.simulation_setup.internal import repository as repo
from febio_platform.simulation_setup.internal.errors import SetupNotFound
from febio_platform.simulation_setup.internal.mesh_storage import mesh_root
from febio_platform.simulation_setup.internal.service import _read_inputs
from febio_platform.simulation_setup.schemas import (
    ContactSnapshot,
    Fixation,
    Force,
    MaterialValues,
    MeshInfo,
    MeshPart,
    MeshPartInfo,
    Movement,
    PartSnapshot,
    SetupSnapshot,
)

#: Suffix of a copied part mesh: ``{part_id}.mesh.json``.
MESH_FILE_SUFFIX = ".mesh.json"


class MeshNotReady(Exception):
    """The setup has no mesh a run can use; ``state`` is the mesh state of spec 009
    (``missing``, ``generating``, ``failed`` or ``out_of_date``)."""

    def __init__(self, state: str) -> None:
        super().__init__(f"the mesh is not ready: {state}")
        self.state = state


def _material(snapshot: dict[str, Any] | None) -> MaterialValues | None:
    if snapshot is None:
        return None
    return MaterialValues(
        name=snapshot["name"],
        model=snapshot["model"],
        density_kg_m3=float(snapshot["density_kg_m3"]),
        parameters={k: float(v) for k, v in dict(snapshot["parameters"]).items()},
    )


def _snapshot(session: Session, setup_id: uuid.UUID) -> SetupSnapshot:
    setup = repo.get_setup(session, setup_id)
    if setup is None:
        raise SetupNotFound(str(setup_id))
    inputs = _read_inputs(session, setup_id)
    parts = []
    for part in sorted(inputs.parts, key=lambda p: str(p.id)):
        fixation = inputs.fixations.get(part.id)
        movement = inputs.movements.get(part.id)
        force = inputs.forces.get(part.id)
        parts.append(
            PartSnapshot(
                part_id=part.id,
                body_id=part.body_id,
                name=part.name,
                max_mesh_size_mm=part.max_mesh_size_mm,
                held_stiff=fixation is not None or movement is not None,
                material=_material(part.material_snapshot),
                fixation=None
                if fixation is None
                else Fixation(x=fixation.fix_x, y=fixation.fix_y, z=fixation.fix_z),
                movement=None
                if movement is None
                else Movement(dx_mm=movement.dx_mm, dy_mm=movement.dy_mm, dz_mm=movement.dz_mm),
                force=None
                if force is None
                else Force(fx_n=force.fx_n, fy_n=force.fy_n, fz_n=force.fz_n),
            )
        )
    contacts = tuple(
        ContactSnapshot(
            contact_id=c.id,
            part_a_id=c.part_a_id,
            part_b_id=c.part_b_id,
            friction_coefficient=c.friction_coefficient,
        )
        for c in sorted(inputs.contacts, key=lambda c: str(c.id))
    )
    return SetupSnapshot(
        setup_id=setup_id, geometry_id=setup.geometry_id, parts=tuple(parts), contacts=contacts
    )


def snapshot_setup(setup_id: uuid.UUID) -> SetupSnapshot:
    """Every input of the setup a run uses, with material values resolved (REQ-RN-030)."""
    with session_scope() as s:
        return _snapshot(s, setup_id)


def _mesh_state(setup_id: uuid.UUID) -> str:
    # The derived state of spec 009, without reconciling or writing anything.
    from febio_platform.simulation_setup.internal.mesh_service import _mesh_view

    view = _mesh_view(setup_id, viewer=uuid.UUID(int=0), owner_id=None)
    return "missing" if view is None else view.state


def copy_mesh(setup_id: uuid.UUID, dest: Path) -> MeshInfo:
    """Copy the setup's ready mesh into ``dest``; raise ``MeshNotReady`` otherwise."""
    with session_scope() as s:
        return _copy_mesh_locked(s, setup_id, dest)


def snapshot_and_copy_mesh(setup_id: uuid.UUID, dest: Path) -> tuple[SetupSnapshot, MeshInfo]:
    """The snapshot and the mesh copy under one setup lock, so they belong together
    (REQ-RN-030, research R6)."""
    with session_scope() as s:
        info = _copy_mesh_locked(s, setup_id, dest)
        return _snapshot(s, setup_id), info


def _copy_mesh_locked(s: Session, setup_id: uuid.UUID, dest: Path) -> MeshInfo:
    # Lock first: a change of the setup then waits until the copy is done, so the state
    # derived below still holds while the files are copied.
    if repo.lock_setup(s, setup_id) is None:
        raise SetupNotFound(str(setup_id))
    state = _mesh_state(setup_id)
    if state != "ready":
        raise MeshNotReady(state)
    dest.mkdir(parents=True, exist_ok=True)
    mesh = mesh_repo.get_by_setup(s, setup_id)
    if (
        mesh is None
        or mesh.generation_id is None
        or mesh.kind is None
        or mesh.axis is None
        or mesh.pending_generation_id is not None
    ):
        raise MeshNotReady("generating" if mesh is not None else "missing")
    rows = sorted(mesh_repo.list_parts(s, mesh.id), key=lambda r: str(r.setup_part_id))
    root = mesh_root(setup_id)
    digest = hashlib.sha256()
    parts = []
    for row in rows:
        name = f"{row.setup_part_id}{MESH_FILE_SUFFIX}"
        shutil.copyfile(root / row.storage_key, dest / name)
        digest.update(name.encode())
        digest.update(hashlib.sha256((dest / name).read_bytes()).digest())
        parts.append(
            MeshPartInfo(
                part_id=row.setup_part_id,
                file=name,
                element_types=dict(row.element_types),
                node_count=row.node_count,
                element_count=row.element_count,
            )
        )
    axis = Axis(name=mesh.axis["name"], origin=tuple(mesh.axis["origin"]))
    cut_planes = {
        part_id: {plane: tuple(ids) for plane, ids in planes.items()}
        for part_id, planes in (mesh.cut_plane_nodes or {}).items()
    }
    head = {
        "kind": mesh.kind,
        "sector_angle_deg": mesh.sector_angle_deg,
        "axis": axis.model_dump(mode="json"),
    }
    digest.update(json.dumps(head, sort_keys=True).encode())
    return MeshInfo(
        kind=mesh.kind,
        sector_angle_deg=mesh.sector_angle_deg,
        axis=axis,
        parts=tuple(parts),
        cut_plane_nodes=cut_planes,
        fingerprint=digest.hexdigest(),
    )


def load_mesh_part(path: Path) -> MeshPart:
    """Read one part mesh copied by :func:`copy_mesh` (spec 009 file format)."""
    if not path.name.endswith(MESH_FILE_SUFFIX):
        raise ValueError(f"not a part mesh file: {path.name}")
    data = json.loads(path.read_text(encoding="utf-8"))
    return MeshPart(
        part_id=uuid.UUID(path.name.removesuffix(MESH_FILE_SUFFIX)),
        nodes=tuple((float(p[0]), float(p[1]), float(p[2])) for p in data["nodes"]),
        elements={
            kind: tuple(tuple(int(i) for i in element) for element in elements)
            for kind, elements in data["elements"].items()
        },
    )
