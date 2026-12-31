"""The material library (spec 003, data-model.md "Module materials").

Changing or deleting a material never touches the copies that setups hold (REQ-SI-038); the
``version`` lets a setup tell that its copy is older than the library (REQ-SI-039).

Every signed-in user reads and copies every material; only the owner changes or deletes a
user material, and nobody changes a predefined one (spec 006, REQ-OW-010, REQ-OW-020).
"""

import uuid
from collections.abc import Collection
from datetime import UTC, datetime

import structlog
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from febio_platform import identity
from febio_platform.core.db import session_scope
from febio_platform.core.http_preconditions import ExpectedVersion
from febio_platform.core.ownership import ItemOwner, OwnerSource
from febio_platform.materials.internal import repository as repo
from febio_platform.materials.internal.errors import (
    MaterialNameTaken,
    MaterialNotFound,
)
from febio_platform.materials.internal.models import Material
from febio_platform.materials.internal.warnings import material_warnings
from febio_platform.materials.schemas import (
    MAX_NAME_LENGTH,
    MaterialInput,
    MaterialModel,
    MaterialView,
    parse_parameters,
)

log = structlog.get_logger(__name__)

NAME_TAKEN_MESSAGE = "Another material already has this name. Choose a different name."


Accounts = dict[uuid.UUID, identity.AccountSummary]


def _accounts(rows: Collection[Material]) -> Accounts:
    """Display name and active state of the owners of these materials and of who changed them last,
    in one query (REQ-OW-013, REQ-AD-036, REQ-GR-061)."""
    ids = (account_id for row in rows for account_id in (row.owner_id, row.last_changed_by))
    return identity.account_summaries({account_id for account_id in ids if account_id is not None})


def _view(row: Material, *, viewer: uuid.UUID, accounts: Accounts) -> MaterialView:
    """The material as ``viewer`` sees it (REQ-OW-013, REQ-OW-014)."""
    model = MaterialModel(row.model)
    parameters = parse_parameters(model, row.parameters)
    owner = accounts.get(row.owner_id) if row.owner_id else None
    changed_by = accounts.get(row.last_changed_by) if row.last_changed_by else None
    return MaterialView(
        material_id=row.id,
        name=row.name,
        model=model,
        density_kg_m3=row.density_kg_m3,
        parameters=parameters,
        predefined=row.predefined,
        estimated_from_shore_a=row.estimated_from_shore_a,
        version=row.version,
        created_at=row.created_at,
        updated_at=row.updated_at,
        last_changed_by=changed_by.display_name if changed_by else None,
        last_changed_at=row.updated_at,
        # Never the owner's ID or sign-in name (REQ-OW-050).
        owner_display_name=owner.display_name if owner else None,
        owner_is_active=owner.is_active if owner else None,
        may_change=row.owner_id is not None and row.owner_id == viewer,
        warnings=material_warnings(parameters),
    )


def _viewed(row: Material, viewer: uuid.UUID) -> MaterialView:
    return _view(row, viewer=viewer, accounts=_accounts([row]))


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


def _logged(change: str, material_id: uuid.UUID, version: int, actor: uuid.UUID) -> None:
    log.info(
        "material_changed",
        material_id=str(material_id),
        change=change,
        version=version,
        account_id=str(actor),
    )


def list_materials(*, viewer: uuid.UUID) -> list[MaterialView]:
    """All materials, whoever owns them, predefined first, then by name (REQ-SI-030,
    REQ-OW-010). ``viewer`` only decides ``may_change``."""
    with session_scope() as s:
        rows = repo.list_materials(s)
    accounts = _accounts(rows)
    return [_view(row, viewer=viewer, accounts=accounts) for row in rows]


def get_material(material_id: uuid.UUID, *, viewer: uuid.UUID) -> MaterialView:
    """One material; every signed-in user may read it (REQ-OW-010). Raises
    ``MaterialNotFound``."""
    with session_scope() as s:
        row = repo.get_material(s, material_id)
        if row is None:
            raise MaterialNotFound(str(material_id))
    return _viewed(row, viewer)


def create_material(data: MaterialInput, *, actor: uuid.UUID) -> MaterialView:
    """Add a user material that belongs to ``actor`` (REQ-OW-001). Raises
    ``MaterialNameTaken``."""
    with session_scope() as s:
        if repo.name_taken(s, data.name):
            raise MaterialNameTaken(NAME_TAKEN_MESSAGE)
        row = Material(id=uuid.uuid4(), predefined=False, version=1, owner_id=actor)
        row.last_changed_by = actor
        _apply(row, data)
        s.add(row)
        _flush_or_name_taken(s)
        s.refresh(row)
    _logged("created", row.id, row.version, actor)
    return _viewed(row, actor)


def update_material(
    material_id: uuid.UUID,
    data: MaterialInput,
    *,
    actor: uuid.UUID,
    expected_version: ExpectedVersion,
) -> MaterialView:
    """Replace the values of a user material and raise its version (REQ-SI-036), unless all
    values are the ones it has (REQ-GR-051).

    Only the owner may (REQ-OW-020), and only on the current version (REQ-GR-053). Raises
    ``MaterialNotFound``, ``MaterialReadOnly``, ``NotMaterialOwner``, ``PreconditionRequired`` or
    ``PreconditionFailed``, then ``MaterialNameTaken``.
    """
    with session_scope() as s:
        row = repo.lock_material_for_change(
            s, material_id, actor, expected_version=expected_version
        )
        if repo.name_taken(s, data.name, except_id=material_id):
            raise MaterialNameTaken(NAME_TAKEN_MESSAGE)
        _apply(row, data)
        # Nothing stored changes when every value is the one the material has (REQ-GR-051).
        is_changed = s.is_modified(row)
        if is_changed:
            row.version += 1
            row.last_changed_by = actor
            row.updated_at = datetime.now(UTC)
            _flush_or_name_taken(s)
            s.refresh(row)
    if is_changed:
        _logged("updated", material_id, row.version, actor)
    return _viewed(row, actor)


def delete_material(
    material_id: uuid.UUID, *, actor: uuid.UUID, expected_version: ExpectedVersion
) -> None:
    """Delete a user material; only the owner may (REQ-OW-020).

    Raises ``MaterialNotFound``, ``MaterialReadOnly``, ``NotMaterialOwner``, then
    ``PreconditionRequired`` or ``PreconditionFailed`` (REQ-GR-052, REQ-GR-053).
    """
    with session_scope() as s:
        row = repo.lock_material_for_change(
            s, material_id, actor, expected_version=expected_version
        )
        s.delete(row)
    _logged("deleted", material_id, row.version, actor)


def _copy_name(session: Session, name: str) -> str:
    """``<name> copy``, then ``<name> copy 2`` …; the name is shortened to keep 100 characters."""
    number = 1
    while True:
        suffix = " copy" if number == 1 else f" copy {number}"
        candidate = name[: MAX_NAME_LENGTH - len(suffix)].rstrip() + suffix
        if not repo.name_taken(session, candidate):
            return candidate
        number += 1


def copy_material(material_id: uuid.UUID, *, actor: uuid.UUID) -> MaterialView:
    """A new user material with the values of any material, predefined ones included.

    Every signed-in user may copy any material; the copy belongs to ``actor`` (REQ-OW-003,
    REQ-OW-011).
    """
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
            owner_id=actor,
            last_changed_by=actor,
        )
        s.add(row)
        _flush_or_name_taken(s)
        s.refresh(row)
    _logged("copied", row.id, row.version, actor)
    return _viewed(row, actor)


def count_materials(*, session: Session, source: OwnerSource) -> int:
    """How many user materials ``source`` selects, for the preview of a transfer
    (REQ-AD-031). Never counts a predefined material."""
    return repo.count_materials(session, source)


def material_owner_counts(*, session: Session) -> dict[uuid.UUID | None, int]:
    """The number of user materials per owner, ``None`` for those without one (REQ-AD-033)."""
    return repo.owner_counts(session)


def material_owner_state(
    *, session: Session, material_id: uuid.UUID, lock: bool = True
) -> ItemOwner | None:
    """The material's name and the state of its owner, or ``None`` when no material has this
    ID. A predefined material has the state ``predefined`` (REQ-OW-043).

    For an administrator's transfer of one material (REQ-AD-030). Locks the material row,
    then reads the owner's account with a shared lock, so neither changes before the caller's
    transaction ends (spec 013, research R4). With ``lock=False`` it takes no lock, for the
    preview (REQ-AD-068).
    """
    row = (
        repo.lock_material(session, material_id)
        if lock
        else repo.get_material(session, material_id)
    )
    if row is None:
        return None
    if row.predefined:
        return ItemOwner(row.name, None, "predefined")
    active = (
        identity.account_active_state(session=session, account_id=row.owner_id, lock=lock)
        if row.owner_id
        else None
    )
    if row.owner_id is None or active is None:
        return ItemOwner(row.name, None, "none")
    return ItemOwner(row.name, row.owner_id, "active" if active else "deactivated")


def transfer_materials(
    *, session: Session, to: uuid.UUID, source: OwnerSource, actor: uuid.UUID | None = None
) -> int:
    """Give the user materials that ``source`` selects to ``to``, in the caller's transaction.

    Returns the number of materials, which is 0 when a ``SingleItem`` names no material.
    Never gives a predefined material an owner: raises ``MaterialReadOnly`` when a
    ``SingleItem`` names one (REQ-OW-043). The caller checks that ``to`` is an active account
    (spec 006, REQ-OW-040 to REQ-OW-042). ``actor`` is the administrator who acts in the app;
    it is not used yet (spec 014, REQ-CH-020).
    """
    del actor
    return repo.transfer_materials(session, to, source)


def material_versions(ids: Collection[uuid.UUID]) -> dict[uuid.UUID, int]:
    """Current versions of the materials that exist; unknown IDs are absent."""
    with session_scope() as s:
        return repo.versions(s, ids)
