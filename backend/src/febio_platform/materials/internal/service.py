"""The material library (spec 003, data-model.md "Module materials").

Changing or deleting a material never touches the copies that setups hold (REQ-SI-038); the
``version`` lets a setup tell that its copy is older than the library (REQ-SI-039).
"""

import uuid
from collections.abc import Collection
from datetime import UTC, datetime

import structlog
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from febio_platform.core.db import session_scope
from febio_platform.materials.internal import repository as repo
from febio_platform.materials.internal.errors import (
    MaterialNameTaken,
    MaterialNotFound,
    MaterialReadOnly,
)
from febio_platform.materials.internal.models import Material
from febio_platform.materials.schemas import (
    MAX_NAME_LENGTH,
    MaterialInput,
    MaterialModel,
    MaterialView,
    parse_parameters,
)

log = structlog.get_logger(__name__)

NAME_TAKEN_MESSAGE = "Another material already has this name. Choose a different name."
READ_ONLY_MESSAGE = (
    "Predefined materials cannot be changed or deleted. Make a copy and change the copy."
)


def _view(row: Material) -> MaterialView:
    model = MaterialModel(row.model)
    return MaterialView(
        material_id=row.id,
        name=row.name,
        model=model,
        density_kg_m3=row.density_kg_m3,
        parameters=parse_parameters(model, row.parameters),
        predefined=row.predefined,
        estimated_from_shore_a=row.estimated_from_shore_a,
        version=row.version,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _apply(row: Material, data: MaterialInput) -> None:
    row.name = data.name
    row.model = data.model.value
    row.density_kg_m3 = data.density_kg_m3
    row.parameters = data.parameters.model_dump()
    row.estimated_from_shore_a = data.estimated_from_shore_a


def _flush_or_name_taken(session: Session) -> None:
    """The unique index is the authority; the check before it only gives the usual answer."""
    try:
        session.flush()
    except IntegrityError as exc:
        if "uq_material_name" in str(exc.orig):
            raise MaterialNameTaken(NAME_TAKEN_MESSAGE) from None
        raise


def _logged(change: str, material_id: uuid.UUID) -> None:
    log.info("material_changed", material_id=str(material_id), change=change)


def list_materials() -> list[MaterialView]:
    """All materials, predefined first, then by name (REQ-SI-030)."""
    with session_scope() as s:
        return [_view(row) for row in repo.list_materials(s)]


def get_material(material_id: uuid.UUID) -> MaterialView:
    with session_scope() as s:
        row = repo.get_material(s, material_id)
        if row is None:
            raise MaterialNotFound(str(material_id))
        return _view(row)


def create_material(data: MaterialInput) -> MaterialView:
    """Add a user material. Raises ``MaterialNameTaken``."""
    with session_scope() as s:
        if repo.name_taken(s, data.name):
            raise MaterialNameTaken(NAME_TAKEN_MESSAGE)
        row = Material(id=uuid.uuid4(), predefined=False, version=1)
        _apply(row, data)
        s.add(row)
        _flush_or_name_taken(s)
        s.refresh(row)
        view = _view(row)
    _logged("created", view.material_id)
    return view


def update_material(material_id: uuid.UUID, data: MaterialInput) -> MaterialView:
    """Replace the values of a user material and raise its version (REQ-SI-036).

    Raises ``MaterialNotFound``, ``MaterialReadOnly``, ``MaterialNameTaken``.
    """
    with session_scope() as s:
        row = repo.lock_material(s, material_id)
        if row is None:
            raise MaterialNotFound(str(material_id))
        if row.predefined:
            raise MaterialReadOnly(READ_ONLY_MESSAGE)
        if repo.name_taken(s, data.name, except_id=material_id):
            raise MaterialNameTaken(NAME_TAKEN_MESSAGE)
        _apply(row, data)
        row.version += 1
        row.updated_at = datetime.now(UTC)
        _flush_or_name_taken(s)
        s.refresh(row)
        view = _view(row)
    _logged("updated", material_id)
    return view


def delete_material(material_id: uuid.UUID) -> None:
    """Delete a user material. Raises ``MaterialNotFound``, ``MaterialReadOnly``."""
    with session_scope() as s:
        row = repo.lock_material(s, material_id)
        if row is None:
            raise MaterialNotFound(str(material_id))
        if row.predefined:
            raise MaterialReadOnly(READ_ONLY_MESSAGE)
        s.delete(row)
    _logged("deleted", material_id)


def _copy_name(session: Session, name: str) -> str:
    """``<name> copy``, then ``<name> copy 2`` …; the name is shortened to keep 100 characters."""
    number = 1
    while True:
        suffix = " copy" if number == 1 else f" copy {number}"
        candidate = name[: MAX_NAME_LENGTH - len(suffix)].rstrip() + suffix
        if not repo.name_taken(session, candidate):
            return candidate
        number += 1


def copy_material(material_id: uuid.UUID) -> MaterialView:
    """A new user material with the values of any material, predefined ones included."""
    with session_scope() as s:
        source = repo.get_material(s, material_id)
        if source is None:
            raise MaterialNotFound(str(material_id))
        row = Material(
            id=uuid.uuid4(),
            name=_copy_name(s, source.name),
            model=source.model,
            density_kg_m3=source.density_kg_m3,
            parameters=dict(source.parameters),
            predefined=False,
            estimated_from_shore_a=source.estimated_from_shore_a,
            version=1,
        )
        s.add(row)
        _flush_or_name_taken(s)
        s.refresh(row)
        view = _view(row)
    _logged("copied", view.material_id)
    return view


def material_versions(ids: Collection[uuid.UUID]) -> dict[uuid.UUID, int]:
    """Current versions of the materials that exist; unknown IDs are absent."""
    with session_scope() as s:
        return repo.versions(s, ids)
