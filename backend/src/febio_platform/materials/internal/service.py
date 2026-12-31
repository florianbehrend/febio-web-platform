"""The material library (spec 003, data-model.md "Module materials").

Changing or deleting a material never touches the copies that setups hold (REQ-SI-038); the
``version`` lets a setup tell that its copy is older than the library (REQ-SI-039).

Every signed-in user reads and copies every material; only the owner changes or deletes a
user material, and nobody changes a predefined one (spec 006, REQ-OW-010, REQ-OW-020).
"""

import uuid
from collections.abc import Collection

import structlog
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from febio_platform import identity
from febio_platform.core.db import session_scope
from febio_platform.core.history import (
    HistoryChange,
    HistoryEntryView,
    HistoryPage,
    decode_cursor,
    encode_cursor,
)
from febio_platform.core.http_preconditions import ExpectedVersion
from febio_platform.core.ownership import OwnerSource
from febio_platform.materials.internal import history
from febio_platform.materials.internal import repository as repo
from febio_platform.materials.internal.errors import (
    MaterialNameTaken,
    MaterialNotFound,
)
from febio_platform.materials.internal.models import Material, MaterialHistory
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


def _account_names(rows: Collection[Material]) -> dict[uuid.UUID, str]:
    """Display names of the owners of these materials and of who changed them last, in one
    query (REQ-OW-013, REQ-GR-061)."""
    ids = (account_id for row in rows for account_id in (row.owner_id, row.last_changed_by))
    return identity.display_names({account_id for account_id in ids if account_id is not None})


def _view(row: Material, *, viewer: uuid.UUID, names: dict[uuid.UUID, str]) -> MaterialView:
    """The material as ``viewer`` sees it (REQ-OW-013, REQ-OW-014)."""
    model = MaterialModel(row.model)
    parameters = parse_parameters(model, row.parameters)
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
        last_changed_by=names.get(row.last_changed_by) if row.last_changed_by else None,
        last_changed_at=row.updated_at,
        # Never the owner's ID or sign-in name (REQ-OW-050).
        owner_display_name=names.get(row.owner_id) if row.owner_id else None,
        may_change=row.owner_id is not None and row.owner_id == viewer,
        warnings=material_warnings(parameters),
    )


def _viewed(row: Material, viewer: uuid.UUID) -> MaterialView:
    return _view(row, viewer=viewer, names=_account_names([row]))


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
    names = _account_names(rows)
    return [_view(row, viewer=viewer, names=names) for row in rows]


def get_material(material_id: uuid.UUID, *, viewer: uuid.UUID) -> MaterialView:
    """One material; every signed-in user may read it (REQ-OW-010). Raises
    ``MaterialNotFound``."""
    with session_scope() as s:
        row = repo.get_material(s, material_id)
        if row is None:
            raise MaterialNotFound(str(material_id))
    return _viewed(row, viewer)


def list_history(
    material_id: uuid.UUID,
    *,
    limit: int,
    cursor: str | None = None,
    after_version: int | None = None,
    viewer: uuid.UUID,
) -> HistoryPage:
    """One page of the changes of a material, newest first (spec 014, REQ-CH-040, REQ-CH-041).

    Every signed-in user may read it, as the material itself. A predefined material has no
    entries (REQ-CH-044). ``viewer`` only decides ``changed_by_me``. Raises
    ``MaterialNotFound``, and 422 for a cursor this API did not return.
    """
    before_seq = None if cursor is None else decode_cursor(cursor)
    try:
        with session_scope() as s:
            if repo.get_material(s, material_id) is None:
                raise MaterialNotFound(str(material_id))
            rows = repo.list_history(
                s, material_id, limit=limit + 1, before_seq=before_seq, after_version=after_version
            )
            accounts = identity.account_labels(
                {row.account_id for row in rows if row.account_id is not None}, session=s
            )
    except MaterialNotFound:
        raise
    except Exception:
        log.exception("history_read_failed", item_kind="material", item_id=str(material_id))
        raise
    shown = rows[:limit]
    return HistoryPage(
        entries=[_history_entry(row, accounts, viewer) for row in shown],
        next_cursor=encode_cursor(shown[-1].seq) if len(rows) > limit else None,
    )


def _history_entry(
    row: MaterialHistory, accounts: dict[uuid.UUID, identity.AccountLabel], viewer: uuid.UUID
) -> HistoryEntryView:
    """An entry without the account's ID or sign-in name (REQ-CH-042)."""
    account = accounts.get(row.account_id) if row.account_id else None
    return HistoryEntryView(
        version=row.version,
        kind=row.kind,
        source=row.source,
        changed_by=None if account is None else account.display_name,
        changed_by_deactivated=account is not None and not account.is_active,
        changed_by_me=row.account_id == viewer,
        changed_at=row.created_at,
        changes=[HistoryChange.model_validate(change) for change in row.changes],
    )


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
        repo.record(row, "created", actor, "request", [])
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
        before = history.Values.of(row)
        _apply(row, data)
        # Empty when every value is the one the material has: no version, no entry (REQ-GR-051,
        # REQ-CH-006).
        changes = history.edited(before, history.Values.of(row))
        if changes:
            _flush_or_name_taken(s)
            repo.touch(row, actor, "request", changes)
            s.refresh(row)
    if changes:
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
        repo.record(row, "copied", actor, "request", history.copied_from(source.name))
        s.refresh(row)
    _logged("copied", row.id, row.version, actor)
    return _viewed(row, actor)


def transfer_materials(*, session: Session, to: uuid.UUID, source: OwnerSource) -> int:
    """Give the user materials that ``source`` selects to ``to``, in the caller's transaction.

    Returns the number of materials, which is 0 when a ``SingleItem`` names no material.
    Never gives a predefined material an owner: raises ``MaterialReadOnly`` when a
    ``SingleItem`` names one (REQ-OW-043). The caller checks that ``to`` is an active account
    (spec 006, REQ-OW-040 to REQ-OW-042).
    """
    return repo.transfer_materials(session, to, source)


def material_versions(ids: Collection[uuid.UUID]) -> dict[uuid.UUID, int]:
    """Current versions of the materials that exist; unknown IDs are absent."""
    with session_scope() as s:
        return repo.versions(s, ids)
