"""Setups and their parts (spec 003, data-model.md "Lifecycle rules").

Every function that changes a setup locks the setup row first (REQ-SI-096), then checks the
owner and ``expected_version``, the version of the setup the change was made on. Each of them
therefore also raises ``PreconditionRequired`` and ``PreconditionFailed`` after ``NotSetupOwner``
(spec 011, REQ-GR-052 to REQ-GR-055), which its docstring does not repeat. Geometries are
never deleted by "check that nobody uses it, then delete": the delete is tried and the
database's refusal means "still in use".
"""

import contextlib
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import BinaryIO

import structlog
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from febio_platform import geometry, identity, jobs, materials
from febio_platform.core.config import get_settings
from febio_platform.core.db import session_scope
from febio_platform.core.history import (
    Change,
    HistoryChange,
    HistoryEntryView,
    HistoryPage,
    decode_cursor,
    encode_cursor,
)
from febio_platform.core.http_preconditions import ExpectedVersion
from febio_platform.core.ownership import ItemOwner, OwnerSource
from febio_platform.geometry import GeometryNotFound, GeometryStatus, GeometryView
from febio_platform.simulation_setup.internal import history, loads
from febio_platform.simulation_setup.internal import models as orm
from febio_platform.simulation_setup.internal import repository as repo
from febio_platform.simulation_setup.internal.errors import (
    ContactExists,
    ContactNotFound,
    ContactPartUnknown,
    DismissConflict,
    DuplicateConflict,
    LoadConflict,
    MaterialUnknown,
    MeshSizeTooLarge,
    PartNameTaken,
    PartNotFound,
    SetupNotFound,
    UploadConflict,
)
from febio_platform.simulation_setup.internal.import_state import import_state
from febio_platform.simulation_setup.internal.models import Setup, SetupPart
from febio_platform.simulation_setup.internal.naming import copy_name, format_limit_mm
from febio_platform.simulation_setup.internal.readiness import evaluate_readiness
from febio_platform.simulation_setup.schemas import (
    ContactInput,
    ContactView,
    Dimensions,
    Fixation,
    Force,
    GeometryImport,
    GeometryInfo,
    ImportStatus,
    LibraryState,
    MaterialAssignment,
    Movement,
    PartUpdate,
    PartView,
    ReadinessReport,
    SetupDetail,
    SetupSummary,
)

log = structlog.get_logger(__name__)

GEOMETRY_IMPORT_JOB_TYPE = "geometry_import"


def utcnow() -> datetime:
    """The clock of the import time limit; a function so tests can move it (REQ-SI-029)."""
    return datetime.now(UTC)


def delete_geometry_if_unused(geometry_id: uuid.UUID | None) -> None:
    """Delete a geometry unless another setup still references it (research R7)."""
    if geometry_id is None:
        return
    with contextlib.suppress(geometry.GeometryInUse):
        geometry.delete_geometry(geometry_id)


def _geometry_or_none(geometry_id: uuid.UUID | None) -> GeometryView | None:
    if geometry_id is None:
        return None
    try:
        return geometry.get_geometry(geometry_id)
    except GeometryNotFound:
        return None


def _pending_import(pending: GeometryView | None) -> GeometryImport | None:
    if pending is None:
        return None
    job = None
    if pending.job_id is not None:
        with contextlib.suppress(jobs.JobNotFound):
            job = jobs.get_job(pending.job_id)
    status, message = import_state(
        pending, job, utcnow(), get_settings().geometry_import_max_wait_seconds
    )
    return GeometryImport(
        geometry_id=pending.id,
        original_filename=pending.original_filename,
        format=pending.format,
        status=status,
        error_message=message,
        job_id=pending.job_id,
        uploaded_at=pending.uploaded_at,
    )


def _material_views(parts: list[SetupPart]) -> dict[uuid.UUID, MaterialAssignment]:
    """The parts' material copies with their state against the library (REQ-SI-039).

    One read of the library for all parts of the setup.
    """
    assigned = [part for part in parts if part.material_snapshot is not None]
    versions = materials.material_versions(
        {part.material_source_id for part in assigned if part.material_source_id is not None}
    )
    views = {}
    for part in assigned:
        current_version = versions.get(part.material_source_id) if part.material_source_id else None
        if current_version is None:
            state = LibraryState.DELETED
        elif current_version > (part.material_source_version or 0):
            state = LibraryState.CHANGED
        else:
            state = LibraryState.CURRENT
        views[part.id] = MaterialAssignment.model_validate(
            {
                **(part.material_snapshot or {}),
                "source_material_id": part.material_source_id,
                "library_state": state,
            }
        )
    return views


@dataclass(frozen=True)
class _Inputs:
    """Everything stored for a setup besides its own row, read in one session."""

    parts: list[SetupPart] = field(default_factory=list)
    fixations: dict[uuid.UUID, orm.Fixation] = field(default_factory=dict)
    movements: dict[uuid.UUID, orm.PrescribedMovement] = field(default_factory=dict)
    forces: dict[uuid.UUID, orm.Force] = field(default_factory=dict)
    contacts: list[orm.Contact] = field(default_factory=list)


def _read_inputs(session: Session, setup_id: uuid.UUID) -> _Inputs:
    return _Inputs(
        parts=repo.list_parts(session, setup_id),
        fixations=repo.loads_by_part(session, orm.Fixation, setup_id),
        movements=repo.loads_by_part(session, orm.PrescribedMovement, setup_id),
        forces=repo.loads_by_part(session, orm.Force, setup_id),
        contacts=repo.list_contacts(session, setup_id),
    )


def _fixation_view(row: orm.Fixation | None) -> Fixation | None:
    return None if row is None else Fixation(x=row.fix_x, y=row.fix_y, z=row.fix_z)


def _movement_view(row: orm.PrescribedMovement | None) -> Movement | None:
    return None if row is None else Movement(dx_mm=row.dx_mm, dy_mm=row.dy_mm, dz_mm=row.dz_mm)


def _force_view(row: orm.Force | None) -> Force | None:
    return None if row is None else Force(fx_n=row.fx_n, fy_n=row.fy_n, fz_n=row.fz_n)


def _contact_view(row: orm.Contact) -> ContactView:
    return ContactView(
        contact_id=row.id,
        part_a_id=row.part_a_id,
        part_b_id=row.part_b_id,
        friction_coefficient=row.friction_coefficient,
        warnings=loads.contact_warnings(row.friction_coefficient),
    )


Accounts = dict[uuid.UUID, identity.AccountSummary]


def _accounts(rows: list[Setup]) -> Accounts:
    """Display name and active state of the owners of these setups and of who changed them last,
    in one query (REQ-OW-013, REQ-AD-036, REQ-GR-061)."""
    ids = (account_id for row in rows for account_id in (row.owner_id, row.last_changed_by))
    return identity.account_summaries({account_id for account_id in ids if account_id is not None})


def _detail(
    setup: Setup,
    inputs: _Inputs,
    *,
    viewer: uuid.UUID,
    accounts: Accounts,
    include_mesh: bool = True,
) -> SetupDetail:
    """The full view of a setup as ``viewer`` sees it (REQ-OW-013, REQ-OW-014)."""
    parts = inputs.parts
    current = _geometry_or_none(setup.geometry_id)
    info = None
    part_views: list[PartView] = []
    if current is not None and current.status is GeometryStatus.READY:
        info = GeometryInfo(
            geometry_id=current.id,
            original_filename=current.original_filename,
            format=current.format,
            size_bytes=current.size_bytes,
            uploaded_at=current.uploaded_at,
            preview_url=f"/api/v1/geometries/{current.id}/preview",
        )
        by_body = {part.body_id: part for part in parts}
        material_views = _material_views(parts)
        for body in current.bodies:  # in file order
            part = by_body.get(body.id)
            if part is None:
                continue
            x, y, z = body.extents
            part_views.append(
                PartView(
                    part_id=part.id,
                    body_id=body.id,
                    name=part.name,
                    source_name=body.source_name,
                    dimensions_mm=Dimensions(x=x, y=y, z=z),
                    volume_mm3=body.volume_mm3,
                    max_mesh_size_mm=part.max_mesh_size_mm,
                    # REQ-SI-057: a fixation or a movement holds the part stiff; a force
                    # does not (REQ-SI-058).
                    held_stiff=part.id in inputs.fixations or part.id in inputs.movements,
                    material=material_views.get(part.id),
                    fixation=_fixation_view(inputs.fixations.get(part.id)),
                    movement=_movement_view(inputs.movements.get(part.id)),
                    force=_force_view(inputs.forces.get(part.id)),
                )
            )
    # Contacts in the order of their parts in the file, so the list does not jump.
    position = {view.part_id: index for index, view in enumerate(part_views)}
    contact_views = sorted(
        (_contact_view(row) for row in inputs.contacts if info is not None),
        key=lambda c: (
            tuple(sorted((position.get(c.part_a_id, 0), position.get(c.part_b_id, 0))))
            + (str(c.contact_id),)
        ),
    )
    from febio_platform.simulation_setup.internal import mesh_service as mesh_svc

    mesh_view = None
    analysis_view = None
    if include_mesh and setup.geometry_id is not None:
        try:
            mesh_view = mesh_svc.read_mesh(setup.id, viewer=viewer)
        except SetupNotFound:
            mesh_view = None
        if info is not None:
            analysis_view = (
                mesh_view.geometry_analysis
                if mesh_view is not None
                else mesh_svc.geometry_analysis_view(info.geometry_id, reconcile=False)
            )
    owner = accounts.get(setup.owner_id) if setup.owner_id else None
    changed_by = accounts.get(setup.last_changed_by) if setup.last_changed_by else None
    detail = SetupDetail(
        setup_id=setup.id,
        name=setup.name,
        geometry=info,
        geometry_import=_pending_import(_geometry_or_none(setup.pending_geometry_id)),
        parts=part_views,
        contacts=contact_views,
        mesh=mesh_view,
        geometry_analysis=analysis_view,
        readiness=ReadinessReport(ready=False, findings=[]),
        created_at=setup.created_at,
        updated_at=setup.updated_at,
        version=setup.version,
        last_changed_by=changed_by.display_name if changed_by else None,
        last_changed_at=setup.updated_at,
        # Never the owner's ID or sign-in name (REQ-OW-050).
        owner_display_name=owner.display_name if owner else None,
        owner_is_active=owner.is_active if owner else None,
        may_change=setup.owner_id is not None and setup.owner_id == viewer,
    )
    return detail.model_copy(update={"readiness": evaluate_readiness(detail)})


@dataclass(frozen=True)
class Versioned[T]:
    """What a change answers, with the version of the setup that the change made.

    Not the version of a later read: if someone else changed the setup in between, the caller
    has not seen that change, and their next one is refused (REQ-GR-053).
    """

    item: T
    version: int


def get_readiness(setup_id: uuid.UUID, *, viewer: uuid.UUID) -> ReadinessReport:
    """The readiness report of a setup, the same as in its full view (REQ-SI-080)."""
    return get_setup(setup_id, viewer=viewer).readiness


def get_setup(setup_id: uuid.UUID, *, viewer: uuid.UUID) -> SetupDetail:
    """Full view of a setup with parts, import state and readiness.

    Every signed-in user may read every setup (REQ-OW-010); ``viewer`` only decides
    ``may_change``.
    """
    with session_scope() as s:
        setup = repo.get_setup(s, setup_id)
        if setup is None:
            raise SetupNotFound(str(setup_id))
        inputs = _read_inputs(s, setup_id)
    return _detail(setup, inputs, viewer=viewer, accounts=_accounts([setup]))


def list_history(
    setup_id: uuid.UUID,
    *,
    limit: int,
    cursor: str | None = None,
    after_version: int | None = None,
    viewer: uuid.UUID,
) -> HistoryPage:
    """One page of the changes of a setup, newest first (spec 014, REQ-CH-040, REQ-CH-041).

    Every signed-in user may read it, as the setup itself. ``viewer`` only decides
    ``changed_by_me``. Raises ``SetupNotFound``, and 422 for a cursor this API did not return.
    """
    before_seq = None if cursor is None else decode_cursor(cursor)
    try:
        with session_scope() as s:
            if repo.get_setup(s, setup_id) is None:
                raise SetupNotFound(str(setup_id))
            rows = repo.list_history(
                s, setup_id, limit=limit + 1, before_seq=before_seq, after_version=after_version
            )
    except SetupNotFound:
        raise
    except Exception:
        log.exception("history_read_failed", item_kind="setup", item_id=str(setup_id))
        raise
    shown = rows[:limit]
    accounts = identity.account_summaries(
        {row.account_id for row in shown if row.account_id is not None}
    )
    return HistoryPage(
        entries=[_history_entry(row, accounts, viewer) for row in shown],
        next_cursor=encode_cursor(shown[-1].seq) if len(rows) > limit else None,
    )


def _history_entry(
    row: orm.SetupHistory, accounts: Accounts, viewer: uuid.UUID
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


def list_setups(*, viewer: uuid.UUID) -> list[SetupSummary]:
    """All setups, whoever owns them, newest change first (REQ-SI-002, REQ-OW-010)."""
    with session_scope() as s:
        rows = [(setup, _read_inputs(s, setup.id)) for setup in repo.list_setups(s)]
    accounts = _accounts([setup for setup, _ in rows])
    summaries = []
    for setup, inputs in rows:
        detail = _detail(setup, inputs, viewer=viewer, accounts=accounts, include_mesh=False)
        summaries.append(
            SetupSummary(
                setup_id=detail.setup_id,
                name=detail.name,
                ready=detail.readiness.ready,
                part_count=len(detail.parts),
                geometry_filename=detail.geometry.original_filename if detail.geometry else None,
                created_at=detail.created_at,
                updated_at=detail.updated_at,
                version=detail.version,
                last_changed_by=detail.last_changed_by,
                last_changed_at=detail.last_changed_at,
                owner_display_name=detail.owner_display_name,
                owner_is_active=detail.owner_is_active,
                may_change=detail.may_change,
            )
        )
    return summaries


def transfer_setups(
    *, session: Session, to: uuid.UUID, source: OwnerSource, actor: uuid.UUID | None = None
) -> int:
    """Give the setups that ``source`` selects to ``to``, in the caller's transaction.

    Returns the number of setups, which is 0 when a ``SingleItem`` names no setup. The
    caller checks that ``to`` is an active account (spec 006, REQ-OW-040 to REQ-OW-042).
    ``actor`` is the administrator who acts in the app; it is not used yet (spec 014 writes it
    into the history of the setup, REQ-CH-020). The server command passes nothing.
    """
    del actor
    return repo.transfer_setups(session, to, source)


def count_setups(*, session: Session, source: OwnerSource) -> int:
    """How many setups ``source`` selects, for the preview of a transfer (REQ-AD-031)."""
    return repo.count_setups(session, source)


def setup_owner_counts(*, session: Session) -> dict[uuid.UUID | None, int]:
    """The number of setups per owner, ``None`` for those without one (REQ-AD-033)."""
    return repo.owner_counts(session)


def setup_owner_state(
    *, session: Session, setup_id: uuid.UUID, lock: bool = True
) -> ItemOwner | None:
    """The setup's name and the state of its owner, or ``None`` when no setup has this ID.

    For an administrator's transfer of one setup (REQ-AD-030). Locks the setup row, then
    reads the owner's account with a shared lock, so neither the owner of the setup nor the
    owner's state changes before the caller's transaction ends (spec 013, research R4). With
    ``lock=False`` it takes no lock, for the preview (REQ-AD-068).
    """
    found = repo.name_and_owner(session, setup_id, lock=lock)
    if found is None:
        return None
    name, owner_id = found
    active = (
        identity.account_active_state(session=session, account_id=owner_id, lock=lock)
        if owner_id
        else None
    )
    if owner_id is None or active is None:
        return ItemOwner(name, None, "none")
    return ItemOwner(name, owner_id, "active" if active else "deactivated")


def create_setup(name: str, *, actor: uuid.UUID) -> SetupDetail:
    """A new empty setup that belongs to ``actor`` (REQ-SI-001, REQ-OW-002)."""
    with session_scope() as s:
        setup = repo.create_setup(s, name, owner_id=actor)
        repo.record(setup, "created", actor, "request", [])
    log.info(
        "setup_changed",
        setup_id=str(setup.id),
        change="created",
        version=setup.version,
        account_id=str(actor),
    )
    return get_setup(setup.id, viewer=actor)


def rename_setup(
    setup_id: uuid.UUID, name: str, *, actor: uuid.UUID, expected_version: ExpectedVersion
) -> SetupDetail:
    """Raises ``SetupNotFound``, ``NotSetupOwner`` (REQ-OW-021)."""
    with session_scope() as s:
        setup = repo.lock_setup_for_change(s, setup_id, actor, expected_version=expected_version)
        changes = history.setup_name(setup.name, name)
        if changes:
            setup.name = name
            repo.touch(setup, actor, "request", changes)
    if changes:
        log.info(
            "setup_changed",
            setup_id=str(setup_id),
            change="renamed",
            version=setup.version,
            account_id=str(actor),
        )
    return get_setup(setup_id, viewer=actor)


def delete_setup(
    setup_id: uuid.UUID, *, actor: uuid.UUID, expected_version: ExpectedVersion
) -> None:
    """Delete the setup with its inputs and, if unused elsewhere, its geometries.

    Answers at once even while an import is running: the worker later finds no row and
    discards its work (REQ-SI-004, REQ-SI-009). Raises ``SetupNotFound``, ``NotSetupOwner``.
    Mesh files are removed with the setup (REQ-ME-054).
    """
    from febio_platform.simulation_setup.internal.mesh_storage import delete_mesh_files

    with session_scope() as s:
        setup = repo.lock_setup_for_change(s, setup_id, actor, expected_version=expected_version)
        geometry_ids = (setup.geometry_id, setup.pending_geometry_id)
        s.delete(setup)
    delete_mesh_files(setup_id)
    for geometry_id in geometry_ids:
        delete_geometry_if_unused(geometry_id)
    log.info(
        "setup_changed",
        setup_id=str(setup_id),
        change="deleted",
        version=setup.version,
        account_id=str(actor),
    )


DUPLICATE_WHILE_PROCESSING_MESSAGE = (
    "The geometry of this setup is still being processed. Wait until it has finished, "
    "then duplicate the setup."
)


def duplicate_setup(setup_id: uuid.UUID, name: str | None, *, actor: uuid.UUID) -> SetupDetail:
    """Create an independent copy of the setup with all its inputs (REQ-SI-006, REQ-SI-007).

    The copy uses the same geometry; the file is not stored twice. An upload that has not
    been taken over is not copied. Without ``name`` the copy is called "<name> copy", or
    "<name> copy 2" … when that name is in use.
    Raises ``SetupNotFound``, and ``DuplicateConflict`` while the source's geometry is being
    processed (REQ-SI-008).

    The source row is locked first, so a deletion of the source at the same moment runs
    before or after. The copy's reference to the geometry is a foreign key: a deletion of
    the source afterwards cannot remove the geometry (REQ-SI-096).

    Every signed-in user may duplicate any setup; the copy belongs to ``actor``
    (REQ-OW-003, REQ-OW-011).
    """
    # Read before the setup is locked (see ``_pending_state``).
    seen = _pending_state(setup_id)
    with session_scope() as s:
        source = repo.lock_setup(s, setup_id)
        if source is None:
            raise SetupNotFound(str(setup_id))
        if seen.processing or source.pending_geometry_id != seen.geometry_id:
            # Processing, or an upload started or ended since the state was read.
            raise DuplicateConflict(DUPLICATE_WHILE_PROCESSING_MESSAGE)
        inputs = _read_inputs(s, setup_id)
        copy = repo.create_setup(
            s, name or copy_name(source.name, repo.setup_names(s)), owner_id=actor
        )
        copy.geometry_id = source.geometry_id
        new_id = {part.id: uuid.uuid4() for part in inputs.parts}
        s.add_all(
            SetupPart(
                id=new_id[part.id],
                setup_id=copy.id,
                body_id=part.body_id,
                name=part.name,
                max_mesh_size_mm=part.max_mesh_size_mm,
                material_snapshot=(
                    None if part.material_snapshot is None else dict(part.material_snapshot)
                ),
                material_source_id=part.material_source_id,
                material_source_version=part.material_source_version,
            )
            for part in inputs.parts
        )
        s.flush()  # the parts exist before what refers to them
        s.add_all(
            orm.Fixation(
                part_id=new_id[row.part_id], fix_x=row.fix_x, fix_y=row.fix_y, fix_z=row.fix_z
            )
            for row in inputs.fixations.values()
        )
        s.add_all(
            orm.PrescribedMovement(
                part_id=new_id[row.part_id], dx_mm=row.dx_mm, dy_mm=row.dy_mm, dz_mm=row.dz_mm
            )
            for row in inputs.movements.values()
        )
        s.add_all(
            orm.Force(part_id=new_id[row.part_id], fx_n=row.fx_n, fy_n=row.fy_n, fz_n=row.fz_n)
            for row in inputs.forces.values()
        )
        for row in inputs.contacts:
            # The new IDs are in another order than the old ones; a pair is stored smaller first.
            part_a_id, part_b_id = loads.ordered_pair(new_id[row.part_a_id], new_id[row.part_b_id])
            s.add(
                orm.Contact(
                    id=uuid.uuid4(),
                    setup_id=copy.id,
                    part_a_id=part_a_id,
                    part_b_id=part_b_id,
                    friction_coefficient=row.friction_coefficient,
                )
            )
        repo.record(copy, "duplicated", actor, "request", history.duplicated_from(source.name))
        copy_id, copy_version = copy.id, copy.version
    log.info(
        "setup_changed",
        setup_id=str(copy_id),
        change="duplicated",
        version=copy_version,
        source_setup_id=str(setup_id),
        account_id=str(actor),
    )
    return get_setup(copy_id, viewer=actor)


def _largest_dimensions(setup_id: uuid.UUID) -> dict[uuid.UUID, float]:
    """Largest bounding-box extent in mm of each body of the setup's geometry."""
    with session_scope() as s:
        setup = repo.get_setup(s, setup_id)
        geometry_id = None if setup is None else setup.geometry_id
    current = _geometry_or_none(geometry_id)
    return {} if current is None else {body.id: max(body.extents) for body in current.bodies}


def update_part(
    setup_id: uuid.UUID,
    part_id: uuid.UUID,
    change: PartUpdate,
    *,
    actor: uuid.UUID,
    expected_version: ExpectedVersion,
) -> Versioned[PartView]:
    """Rename a part and/or set its maximum mesh size; nothing is stored if one is refused.

    Names are unique within a setup, ignoring letter case (REQ-SI-023). The mesh size may be
    at most the part's largest dimension (REQ-SI-072); ``PartUpdate`` checks the
    minimum. Raises ``SetupNotFound``, ``PartNotFound``, ``NotSetupOwner``,
    ``PartNameTaken``, ``MeshSizeTooLarge``.
    """
    # Read before the setup is locked, as in ``assign_material``. If the geometry is replaced
    # in between, the part no longer exists and the request ends with ``PartNotFound``.
    largest = _largest_dimensions(setup_id) if change.max_mesh_size_mm is not None else {}
    changes: list[Change] = []
    logged: list[str] = []
    with session_scope() as s:
        setup = repo.lock_setup(s, setup_id)
        if setup is None:
            raise SetupNotFound(str(setup_id))
        part = repo.get_part(s, setup_id, part_id)
        if part is None:
            raise PartNotFound(str(part_id))
        repo.check_owner(setup, actor)  # after "not found" (REQ-OW-023)
        repo.check_version(setup, actor, expected_version)
        old_name = part.name  # how both changes name the part (REQ-CH-004)
        if change.name is not None:
            if repo.part_name_taken(s, setup_id, change.name, except_part_id=part_id):
                raise PartNameTaken("Another part of this setup already has this name.")
            if renamed := history.part_name(old_name, change.name):
                part.name = change.name
                changes += renamed
                logged.append("part_renamed")
        if change.max_mesh_size_mm is not None:
            limit = largest.get(part.body_id)
            if limit is None:
                raise PartNotFound(str(part_id))
            if change.max_mesh_size_mm > limit:
                raise MeshSizeTooLarge(
                    "The maximum mesh size cannot be larger than the largest dimension of "
                    f"the part ({format_limit_mm(limit)} mm)."
                )
            if resized := history.mesh_size(
                old_name, part.max_mesh_size_mm, change.max_mesh_size_mm
            ):
                part.max_mesh_size_mm = change.max_mesh_size_mm
                changes += resized
                logged.append("mesh_size_set")
        if changes:
            repo.touch(setup, actor, "request", changes)
        version = setup.version
    for name in logged:
        log.info(
            "setup_changed",
            setup_id=str(setup_id),
            change=name,
            version=version,
            part_id=str(part_id),
            account_id=str(actor),
        )
    return Versioned(_part_view(setup_id, part_id, actor), version)


def _part_view(setup_id: uuid.UUID, part_id: uuid.UUID, viewer: uuid.UUID) -> PartView:
    for view in get_setup(setup_id, viewer=viewer).parts:
        if view.part_id == part_id:
            return view
    raise PartNotFound(str(part_id))


def assign_material(
    setup_id: uuid.UUID,
    part_id: uuid.UUID,
    material_id: uuid.UUID,
    *,
    actor: uuid.UUID,
    expected_version: ExpectedVersion,
) -> Versioned[PartView]:
    """Copy the library material's current values into the part (REQ-SI-045, REQ-SI-048).

    The part keeps its copy when the library material is changed or deleted later
    (REQ-SI-038). Assigning the material the part already came from updates the copy
    (REQ-SI-049); when the part already holds the current values nothing changes
    (REQ-CH-012). Raises ``SetupNotFound``, ``PartNotFound``, ``NotSetupOwner``,
    ``MaterialUnknown``. Any material of the library may be assigned, whoever owns it
    (REQ-OW-012).
    """
    # Read before the setup is locked: the library uses its own session, and a request must
    # not hold the lock and one connection while it waits for a second connection.
    try:
        material = materials.get_material(material_id, viewer=actor)
    except materials.MaterialNotFound:
        material = None

    def apply(s: Session, part: SetupPart) -> list[Change]:
        if material is None:  # reported after an unknown setup or part
            raise MaterialUnknown(str(material_id))
        snapshot: dict[str, object] = {
            "name": material.name,
            "model": material.model.value,
            "density_kg_m3": material.density_kg_m3,
            "parameters": material.parameters.model_dump(),
            "estimated_from_shore_a": material.estimated_from_shore_a,
        }
        old, old_id = part.material_snapshot, part.material_source_id
        old_version = part.material_source_version
        if (old, old_id, old_version) == (snapshot, material.material_id, material.version):
            return []
        part.material_snapshot = snapshot
        part.material_source_id = material.material_id
        part.material_source_version = material.version
        if old is not None and old_id == material.material_id:
            return history.material_values(part.name, material.name, old_version, material.version)
        return history.material(part.name, old["name"] if old else None, material.name)

    return _change_part(setup_id, part_id, "material_assigned", apply, actor, expected_version)


def remove_material(
    setup_id: uuid.UUID, part_id: uuid.UUID, *, actor: uuid.UUID, expected_version: ExpectedVersion
) -> Versioned[PartView]:
    """Leave the part without a material (REQ-SI-046).

    Raises ``SetupNotFound``, ``PartNotFound``, ``NotSetupOwner``.
    """

    def apply(s: Session, part: SetupPart) -> list[Change]:
        old = part.material_snapshot
        if old is None:
            return []
        part.material_snapshot = None
        part.material_source_id = None
        part.material_source_version = None
        return history.material(part.name, old["name"], None)

    return _change_part(setup_id, part_id, "material_removed", apply, actor, expected_version)


def _change_part(
    setup_id: uuid.UUID,
    part_id: uuid.UUID,
    change: str,
    apply: Callable[[Session, SetupPart], list[Change]],
    actor: uuid.UUID,
    expected_version: ExpectedVersion,
) -> Versioned[PartView]:
    """Lock the setup, apply a change to one of its parts, log it, return the part.

    The lock comes first and ``apply`` reads what it checks afterwards, so two changes of
    one setup run one after the other (REQ-SI-096). It returns what it changed; when that is
    nothing, the setup keeps its version and gets no history entry (REQ-CH-006).
    Raises ``SetupNotFound``, ``PartNotFound``, then ``NotSetupOwner`` (REQ-OW-023,
    REQ-OW-024).
    """
    with session_scope() as s:
        setup = repo.lock_setup(s, setup_id)
        if setup is None:
            raise SetupNotFound(str(setup_id))
        part = repo.get_part(s, setup_id, part_id)
        if part is None:
            raise PartNotFound(str(part_id))
        repo.check_owner(setup, actor)  # after "not found" (REQ-OW-023)
        repo.check_version(setup, actor, expected_version)
        changes = apply(s, part)
        if changes:
            repo.touch(setup, actor, "request", changes)
        version = setup.version
    if changes:
        log.info(
            "setup_changed",
            setup_id=str(setup_id),
            change=change,
            version=version,
            part_id=str(part_id),
            account_id=str(actor),
        )
    return Versioned(_part_view(setup_id, part_id, actor), version)


def set_fixation(
    setup_id: uuid.UUID,
    part_id: uuid.UUID,
    data: Fixation,
    *,
    actor: uuid.UUID,
    expected_version: ExpectedVersion,
) -> Versioned[PartView]:
    """Fix the part in the given directions; replaces an earlier fixation (REQ-SI-050).

    Raises ``LoadConflict`` if the part has a prescribed movement in one of them (REQ-SI-054).
    """

    def apply(s: Session, part: SetupPart) -> list[Change]:
        movement = _movement_view(s.get(orm.PrescribedMovement, part.id))
        directions = loads.conflicting_directions(data, movement)
        if directions:
            raise LoadConflict(loads.fixation_refused(directions))
        row = s.get(orm.Fixation, part.id)
        changes = history.fixation(part.name, _fixation_view(row), data)
        if row is None:
            row = orm.Fixation(part_id=part.id)
            s.add(row)
        row.fix_x, row.fix_y, row.fix_z = data.x, data.y, data.z
        return changes

    return _change_part(setup_id, part_id, "fixation_set", apply, actor, expected_version)


def set_movement(
    setup_id: uuid.UUID,
    part_id: uuid.UUID,
    data: Movement,
    *,
    actor: uuid.UUID,
    expected_version: ExpectedVersion,
) -> Versioned[PartView]:
    """Prescribe the movement of the whole part; replaces an earlier one (REQ-SI-051).

    Raises ``LoadConflict`` if the part is fixed in a direction it would move in (REQ-SI-054).
    """

    def apply(s: Session, part: SetupPart) -> list[Change]:
        fixation = _fixation_view(s.get(orm.Fixation, part.id))
        directions = loads.conflicting_directions(fixation, data)
        if directions:
            raise LoadConflict(loads.movement_refused(directions))
        row = s.get(orm.PrescribedMovement, part.id)
        changes = history.movement(part.name, _movement_view(row), data)
        if row is None:
            row = orm.PrescribedMovement(part_id=part.id)
            s.add(row)
        row.dx_mm, row.dy_mm, row.dz_mm = data.dx_mm, data.dy_mm, data.dz_mm
        return changes

    return _change_part(setup_id, part_id, "movement_set", apply, actor, expected_version)


def set_force(
    setup_id: uuid.UUID,
    part_id: uuid.UUID,
    data: Force,
    *,
    actor: uuid.UUID,
    expected_version: ExpectedVersion,
) -> Versioned[PartView]:
    """Put a force on the part; replaces an earlier one (REQ-SI-052). Never a conflict."""

    def apply(s: Session, part: SetupPart) -> list[Change]:
        row = s.get(orm.Force, part.id)
        changes = history.force(part.name, _force_view(row), data)
        if row is None:
            row = orm.Force(part_id=part.id)
            s.add(row)
        row.fx_n, row.fy_n, row.fz_n = data.fx_n, data.fy_n, data.fz_n
        return changes

    return _change_part(setup_id, part_id, "force_set", apply, actor, expected_version)


def _remove_load(
    setup_id: uuid.UUID,
    part_id: uuid.UUID,
    model: type[orm.Fixation | orm.PrescribedMovement | orm.Force],
    change: str,
    actor: uuid.UUID,
    expected_version: ExpectedVersion,
) -> Versioned[PartView]:
    """Remove a load; a part without one stays as it is (REQ-SI-055)."""

    def apply(s: Session, part: SetupPart) -> list[Change]:
        match row := s.get(model, part.id):
            case None:
                return []
            case orm.Fixation():
                changes = history.fixation(part.name, _fixation_view(row), None)
            case orm.PrescribedMovement():
                changes = history.movement(part.name, _movement_view(row), None)
            case orm.Force():
                changes = history.force(part.name, _force_view(row), None)
        s.delete(row)
        return changes

    return _change_part(setup_id, part_id, change, apply, actor, expected_version)


def remove_fixation(
    setup_id: uuid.UUID, part_id: uuid.UUID, *, actor: uuid.UUID, expected_version: ExpectedVersion
) -> Versioned[PartView]:
    return _remove_load(
        setup_id, part_id, orm.Fixation, "fixation_removed", actor, expected_version
    )


def remove_movement(
    setup_id: uuid.UUID, part_id: uuid.UUID, *, actor: uuid.UUID, expected_version: ExpectedVersion
) -> Versioned[PartView]:
    return _remove_load(
        setup_id, part_id, orm.PrescribedMovement, "movement_removed", actor, expected_version
    )


def remove_force(
    setup_id: uuid.UUID, part_id: uuid.UUID, *, actor: uuid.UUID, expected_version: ExpectedVersion
) -> Versioned[PartView]:
    return _remove_load(setup_id, part_id, orm.Force, "force_removed", actor, expected_version)


def _contact_part_names(session: Session, setup: Setup, contact: orm.Contact) -> tuple[str, str]:
    """The names of the two parts of a contact, in file order as the input screen shows them."""
    pair = [session.get_one(SetupPart, i) for i in (contact.part_a_id, contact.part_b_id)]
    if setup.geometry_id is not None:
        bodies = geometry.get_geometry(setup.geometry_id, session=session).bodies
        position = {body.id: index for index, body in enumerate(bodies)}
        pair.sort(key=lambda part: position.get(part.body_id, len(position)))
    return pair[0].name, pair[1].name


CONTACT_EXISTS_MESSAGE = "These two parts already have a contact. Change its friction instead."


def _contact_logged(
    setup_id: uuid.UUID, contact_id: uuid.UUID, change: str, version: int, actor: uuid.UUID
) -> None:
    log.info(
        "setup_changed",
        setup_id=str(setup_id),
        change=change,
        version=version,
        contact_id=str(contact_id),
        account_id=str(actor),
    )


def create_contact(
    setup_id: uuid.UUID, data: ContactInput, *, actor: uuid.UUID, expected_version: ExpectedVersion
) -> Versioned[ContactView]:
    """Define a contact between two different parts of the setup (REQ-SI-060, REQ-SI-061).

    Raises ``SetupNotFound``, ``NotSetupOwner``, ``ContactPartUnknown`` and ``ContactExists``.
    The parts are input, not the item, so a wrong part is a 422 after the owner check.
    """
    with session_scope() as s:
        setup = repo.lock_setup_for_change(s, setup_id, actor, expected_version=expected_version)
        unknown = [
            name
            for name, part_id in (("part_a_id", data.part_a_id), ("part_b_id", data.part_b_id))
            if repo.get_part(s, setup_id, part_id) is None
        ]
        if unknown:
            raise ContactPartUnknown(unknown)
        part_a_id, part_b_id = loads.ordered_pair(data.part_a_id, data.part_b_id)
        if repo.contact_of_pair(s, setup_id, part_a_id, part_b_id) is not None:
            raise ContactExists(CONTACT_EXISTS_MESSAGE)
        row = orm.Contact(
            id=uuid.uuid4(),
            setup_id=setup_id,
            part_a_id=part_a_id,
            part_b_id=part_b_id,
            friction_coefficient=data.friction_coefficient,
        )
        s.add(row)
        try:
            s.flush()
        except IntegrityError as exc:  # the unique constraint is the last word
            diag = getattr(exc.orig, "diag", None)
            if getattr(diag, "constraint_name", None) == "uq_contact_pair":
                raise ContactExists(CONTACT_EXISTS_MESSAGE) from None
            raise
        changes = history.contact_created(
            *_contact_part_names(s, setup, row), data.friction_coefficient
        )
        repo.touch(setup, actor, "request", changes)
        version = setup.version
        view = _contact_view(row)
    _contact_logged(setup_id, view.contact_id, "contact_created", version, actor)
    return Versioned(view, version)


def update_contact(
    setup_id: uuid.UUID,
    contact_id: uuid.UUID,
    friction_coefficient: float,
    *,
    actor: uuid.UUID,
    expected_version: ExpectedVersion,
) -> Versioned[ContactView]:
    """Change the coefficient of friction (REQ-SI-063).

    Raises ``SetupNotFound``, ``ContactNotFound``, ``NotSetupOwner``.
    """
    with session_scope() as s:
        setup = repo.lock_setup(s, setup_id)
        if setup is None:
            raise SetupNotFound(str(setup_id))
        row = repo.get_contact(s, setup_id, contact_id)
        if row is None:
            raise ContactNotFound(str(contact_id))
        repo.check_owner(setup, actor)  # after "not found" (REQ-OW-023)
        repo.check_version(setup, actor, expected_version)
        changes = history.contact_friction(
            *_contact_part_names(s, setup, row), row.friction_coefficient, friction_coefficient
        )
        if changes:
            row.friction_coefficient = friction_coefficient
            repo.touch(setup, actor, "request", changes)
        version = setup.version
        view = _contact_view(row)
    if changes:
        _contact_logged(setup_id, contact_id, "contact_updated", version, actor)
    return Versioned(view, version)


def delete_contact(
    setup_id: uuid.UUID,
    contact_id: uuid.UUID,
    *,
    actor: uuid.UUID,
    expected_version: ExpectedVersion,
) -> int:
    """Remove a contact (REQ-SI-063).

    Raises ``SetupNotFound``, ``ContactNotFound``, ``NotSetupOwner``.
    """
    with session_scope() as s:
        setup = repo.lock_setup(s, setup_id)
        if setup is None:
            raise SetupNotFound(str(setup_id))
        row = repo.get_contact(s, setup_id, contact_id)
        if row is None:
            raise ContactNotFound(str(contact_id))
        repo.check_owner(setup, actor)  # after "not found" (REQ-OW-023)
        repo.check_version(setup, actor, expected_version)
        changes = history.contact_deleted(*_contact_part_names(s, setup, row))
        s.delete(row)
        repo.touch(setup, actor, "request", changes)
        version = setup.version
    _contact_logged(setup_id, contact_id, "contact_deleted", version, actor)
    return version


@dataclass(frozen=True)
class _PendingState:
    """The upload of a setup that is not taken over yet, as it was read without a lock."""

    geometry_id: uuid.UUID | None
    processing: bool
    filename: str | None


def _pending_state(setup_id: uuid.UUID) -> _PendingState:
    """Read whether the setup's pending upload is still being processed.

    Called before the setup is locked: the geometry and the job are read in sessions of
    their own, and a request must not hold the lock and one connection while it waits for
    a second connection. Under the lock the caller only compares ``pending_geometry_id``
    with ``geometry_id``; if it differs, an upload started or ended in between.
    """
    with session_scope() as s:
        setup = repo.get_setup(s, setup_id)
        geometry_id = None if setup is None else setup.pending_geometry_id
    pending = _pending_import(_geometry_or_none(geometry_id))
    return _PendingState(
        geometry_id,
        processing=pending is not None and pending.status is ImportStatus.PROCESSING,
        filename=None if pending is None else pending.original_filename,
    )


DISMISS_WHILE_PROCESSING_MESSAGE = (
    "The uploaded file of this setup is still being processed. Wait until it has finished."
)


def dismiss_failed_import(
    setup_id: uuid.UUID, *, actor: uuid.UUID, expected_version: ExpectedVersion
) -> SetupDetail:
    """Remove a failed upload from the setup (REQ-SI-105, REQ-SI-106).

    The setup's geometry, parts and inputs stay. Without a pending upload nothing changes.
    Raises ``SetupNotFound``, ``NotSetupOwner``, and ``DismissConflict`` while the upload is
    being processed.

    As for an upload, the import state is read before the setup is locked (see
    ``_pending_state``); under the lock a changed ``pending_geometry_id`` means that an
    upload started or ended in between, and the request is refused. A job of the dismissed
    upload that still runs later finds that it is no longer pending and discards its work.
    """
    seen = _pending_state(setup_id)
    with session_scope() as s:
        setup = repo.lock_setup_for_change(s, setup_id, actor, expected_version=expected_version)
        dismissed = setup.pending_geometry_id
        if dismissed is None:
            pass  # nothing to dismiss, also when an import ended in between
        elif seen.processing or dismissed != seen.geometry_id:
            raise DismissConflict(DISMISS_WHILE_PROCESSING_MESSAGE)
        else:
            setup.pending_geometry_id = None
            repo.touch(setup, actor, "request", history.pending_file(seen.filename, None))
    if dismissed is not None:
        delete_geometry_if_unused(dismissed)
        log.info(
            "setup_changed",
            setup_id=str(setup_id),
            change="failed_upload_dismissed",
            version=setup.version,
            account_id=str(actor),
        )
    return get_setup(setup_id, viewer=actor)


def start_geometry_upload(
    setup_id: uuid.UUID,
    filename: str,
    stream: BinaryIO,
    replace: bool,
    *,
    actor: uuid.UUID,
    expected_version: ExpectedVersion,
) -> SetupDetail:
    """Store an uploaded file for the setup and queue its import (REQ-SI-014, REQ-SI-018).

    The previous geometry and the inputs that refer to it stay until the new one is ready.
    Raises ``SetupNotFound``, ``NotSetupOwner`` (before anything is stored), ``UploadConflict``,
    the geometry module's upload errors, and ``jobs.QueueUnavailable`` (then nothing was
    stored).
    """
    structlog.contextvars.bind_contextvars(setup_id=str(setup_id))
    try:
        return _start_geometry_upload(setup_id, filename, stream, replace, actor, expected_version)
    finally:
        structlog.contextvars.unbind_contextvars("setup_id")


def _take_upload_back(
    setup_id: uuid.UUID,
    refused_id: uuid.UUID,
    filename: str,
    previous_pending: uuid.UUID | None,
    actor: uuid.UUID,
) -> None:
    """Undo an upload whose import could not be queued (spec 011 research R6).

    A change of its own: the version of the upload was committed and may have been read, so it
    must not stand for the state after it as well (REQ-GR-051, REQ-GR-053). The history says
    that the upload was taken back (REQ-CH-009). The owner is not checked again: this undoes
    the request's own change.
    """
    with session_scope() as s:
        setup = repo.lock_setup(s, setup_id)
        if setup is None or setup.pending_geometry_id != refused_id:
            return
        setup.pending_geometry_id = previous_pending
        repo.touch(setup, actor, "request", history.upload_taken_back(filename))


def _start_geometry_upload(
    setup_id: uuid.UUID,
    filename: str,
    stream: BinaryIO,
    replace: bool,
    actor: uuid.UUID,
    expected_version: ExpectedVersion,
) -> SetupDetail:
    from febio_platform.simulation_setup.internal.import_job import GeometryImportParams

    new_id: uuid.UUID | None = None
    # Read before the setup is locked (see ``_pending_state``).
    seen = _pending_state(setup_id)
    try:
        with session_scope() as s:
            # The owner is checked before the file is stored (REQ-OW-021).
            setup = repo.lock_setup_for_change(
                s, setup_id, actor, expected_version=expected_version
            )
            previous_pending = setup.pending_geometry_id
            if seen.processing or previous_pending != seen.geometry_id:
                # Processing, or another upload started or ended since the state was read.
                raise UploadConflict(
                    "A geometry file of this setup is still being processed. "
                    "Wait until it has finished."
                )
            if setup.geometry_id is not None and not replace:
                raise UploadConflict(
                    "The setup already has a geometry. Confirm that the geometry and the "
                    "inputs that refer to its parts are to be replaced."
                )
            stored = geometry.store_upload(filename, stream, session=s)
            new_id = stored.id
            setup.pending_geometry_id = new_id
            # Always an entry, also for a file with the same name (REQ-CH-013).
            stored_name = stored.original_filename
            repo.touch(setup, actor, "request", history.pending_file(seen.filename, stored_name))
            version = setup.version
    except Exception:
        if new_id is not None:
            geometry.delete_geometry(new_id)  # the row was rolled back; this removes the file
        raise

    try:
        job = jobs.submit_job(
            GEOMETRY_IMPORT_JOB_TYPE,
            GeometryImportParams(setup_id=setup_id, geometry_id=new_id, requested_by=actor),
        )
    except jobs.QueueUnavailable:
        _take_upload_back(setup_id, new_id, stored_name, previous_pending, actor)
        delete_geometry_if_unused(new_id)
        raise
    geometry.attach_job(new_id, job.job_id)
    # The earlier upload had failed; its files are no longer needed. A job of it that still
    # runs later finds that it is no longer pending and discards its work.
    delete_geometry_if_unused(previous_pending)
    log.info(
        "setup_changed",
        setup_id=str(setup_id),
        change="geometry_uploaded",
        version=version,
        account_id=str(actor),
    )
    return get_setup(setup_id, viewer=actor)
