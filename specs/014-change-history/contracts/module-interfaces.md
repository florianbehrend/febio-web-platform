# Module Interfaces: History of Changes

Changes to public surfaces (`__init__.py`, `schemas.py`, `router.py`), ADR-006. No new module.

## `core`

`core/history.py` (new, pure, imports no feature module):

```python
class Change(TypedDict): field: str; subject: dict[str, str]; old: JsonValue; new: JsonValue; unit: str | None
Kind = Literal["created", "duplicated", "copied", "changed", "geometry_imported",
               "geometry_import_failed", "owner_transferred", "shared", "unshared", "baseline"]
Source = Literal["request", "processing", "administrator", "system"]
def changed(field, old, new, *, subject=None, unit=None) -> Change | None   # None when old == new
def change(field, old, new, *, subject=None, unit=None) -> Change           # always (research R3)
def encode_cursor(seq: int) -> str
def decode_cursor(cursor: str) -> int                                        # ProblemError 422 when malformed
HistoryEntryView, HistoryPage                                                # Pydantic response models
```

## `identity`

`__init__.py`: `account_labels(ids, *, session=None) -> dict[UUID, AccountLabel]` with display
name and active state (research R11). Not `account_refs`: `AccountRef` already exists there for
log events and must hold no display name.

## `groups` (spec 011)

`__init__.py`: `before_group_delete(lock_items, record)`, where
`lock_items(session, group_id) -> None` runs before the group row is locked and
`record(session, group_id, group_name, actor_id | None) -> None` after it, both in the
transaction of the deletion and before the group is deleted. `record` reads the sharings again
and locks the items it finds, also one shared between the two calls (research R10).

## `simulation_setup`

- `internal/repository.py`: `touch(setup, actor, source, changes, kind="changed") -> int`
  (replaces the two-argument form of spec 011; refuses empty `changes`; returns the entry's
  `seq`), `record(setup, kind, actor, source, changes)` (refuses empty `changes` except for
  `created` and `baseline`; also writes the first entry of a new setup, research R4) and
  `remove_upload_entry(setup, seq) -> bool` for the step that takes a refused upload back: it
  deletes the entry only while no later entry exists and returns whether it did, and the step
  restores the version only then (research R6).
- `transfer_setups` gains the optional keyword `actor: uuid.UUID | None = None`, the
  administrator who acts in the app (spec 013 adds the same keyword; whichever is merged first
  adds it). It locks the selected setups in the order of their ids, reads each owner under
  that lock, and leaves out (with no entry) a setup that already has the new owner (research
  R4).
- `internal/models.py`: `SetupHistory`.
- `router.py`: `listSetupHistory`. `schemas.py`: re-exports `HistoryPage`.
- `__init__.py`: registers its `before_group_delete` callback (PR B).

## `materials`

The same shape with `MaterialHistory` and `listMaterialHistory` (PR B).

## `app`

`app/ownership.py` (the transfer command) keeps calling the public transfer functions of the two
features; these now record the `owner_transferred` entry (PR B).

## Checks

- Architecture test: no call of `repo.touch` without `changes`; no `UPDATE` on the history
  tables outside migrations; no `DELETE` outside migrations and `remove_upload_entry`.
- `backend/tests/ownership_requests.py`: every entry of `ITEM_WRITE_REQUESTS` gains `history=`,
  and `always_records=True` for `uploadSetupGeometry`, which records every accepted call
  (research R12).
