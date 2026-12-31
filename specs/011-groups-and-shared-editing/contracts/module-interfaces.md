# Module Interfaces: Groups and Shared Editing

Changes to public surfaces (`__init__.py`, `schemas.py`, `router.py`), ADR-006.

## `core`

- `core/ownership.py` gains `Access`, `Need`, `decide(...)`, `allows(...)` (research R4). Pure,
  no imports from features.
- `core/http_preconditions.py` (new): `if_match_version(request) -> int | None` (FastAPI
  dependency, 400 when malformed); `PreconditionRequired` and `PreconditionFailed(current_version,
  last_changed_by, last_changed_at)` exceptions mapped to 428/412 Problem Details in
  `core/errors.py`.

## `identity`

- `router.py`: `listAccounts`.
- `__init__.py`: `active_accounts() -> list[AccountOption]` (id, display name).

## `groups` (new module, layer between features and identity)

```python
groups_of(account_id: UUID) -> frozenset[UUID]          # groups the account is in
is_member(group_id: UUID, account_id: UUID) -> bool
is_manager(group_id: UUID, account_id: UUID) -> bool
group_refs(ids: Collection[UUID]) -> dict[UUID, GroupRef]  # id -> name, for responses
GroupRef                                                 # schemas: {id, name}
router                                                   # the group operations
# for the administrator command only:
list_groups_detail() -> list[GroupDetail]
lock_group(session, group_id: UUID) -> GroupRef          # for the rest of the transaction
make_manager(session, group_id: UUID, account_id: UUID) -> bool  # False: already a manager
delete_group(session, group_id: UUID) -> None
```

All functions that take a `Session` take it as the first argument when called inside another
module's transaction (`groups_of(session, actor)`), so the decision of research R3 reads in the
same transaction. New contract in `backend/pyproject.toml`: `groups.internal` is private; the
layers contract gains `febio_platform.groups` between the feature layer and `identity`;
`MODULES` in `tests/architecture/test_module_layout.py` gains `groups`.

## `simulation_setup`

- `lock_setup_for_change(session, setup_id, actor, *, need=Need.CHANGE, expected_version)`;
  `repo.touch(setup, actor)`.
- `GeometryImportParams.requested_by` (research R7).
- `share_setup`, `unshare_setup` and the router operations of [rest-api.md](rest-api.md).
- `may_start_runs(setup_id, actor) -> bool` for issue #45 (research R14).
- `setups_shared_with(session, group_id) -> int` and `share_as_administrator(session, ...)`,
  `unshare_as_administrator(session, ...)` for the administrator command; the last two return the
  name of the setup.

## `materials`

The same shape as `simulation_setup`, for materials (PR 1 version, PR 3 sharing).

## `app`

- `main.py`: includes the `groups` router with `include_protected`.
- `app/groups.py` (new): the administrator command ([groups-cli.md](groups-cli.md)).
