# Module Interfaces: Administrator Role

Changes to public surfaces (`__init__.py`, `schemas.py`, `router.py`), ADR-006.

## `identity`

- `schemas.py`: `CurrentAccount` and `SessionView` gain `is_administrator` and
  `must_change_password`. `AccountRecord` gains both and `account_id`.
- `__init__.py`, new:

  ```python
  require_administrator(account = Depends(current_account)) -> CurrentAccount   # 403 otherwise
  grant_administrator(account_id, *, session) -> AccountRecord
  revoke_administrator(account_id, *, session) -> AccountRecord    # LastAdministrator
  set_temporary_password(account_id, password: SecretStr, *, session) -> int   # sessions ended
  LastAdministrator, PasswordChangeRequired                         # errors
  PASSWORD_CHANGE_OPERATION_IDS = frozenset({"getSession", "changePassword", "signOut"})
  ```

- `create_account`, `deactivate_account`, `reactivate_account`, `set_password` and
  `list_accounts` gain the keyword `session=` (optional; they open their own when it is absent,
  as today). `create_account` gains `temporary: bool = False`. `deactivate_account` removes the
  role and may raise `LastAdministrator`.
- `internal/dependencies.py`: `require_session` refuses with `PasswordChangeRequired` outside
  `PASSWORD_CHANGE_OPERATION_IDS` (research R7).

## `administration` (new module, layer between `app` and the feature modules)

```python
router                                                    # the operations under /admin
record_command(session, action, *, target_kind, target_id, target_name, details=None) -> None
RecordEntryView, AdminAccountView, TransferSelection, …   # schemas
```

Internals: `internal/models.py` (`AdministrationRecord`), `internal/record.py`,
`internal/accounts.py`, `internal/ownership.py` (PR 2), `internal/groups.py` (PR 3),
`internal/errors.py`.

New contract in `backend/pyproject.toml`: `febio_platform.administration.internal` is private;
the layers contract gains `febio_platform.administration` between `febio_platform.app` and the
feature layer; `MODULES` in `backend/tests/architecture/test_module_layout.py` gains
`administration`.

## `simulation_setup` and `materials` (PR 2, PR 3)

- `transfer_setups` and `transfer_materials` *(existing)* are reused. New:
  `count_setups(session, *, owner_id | no_owner)` and `count_materials(...)` for the preview and
  the overview, and `deactivated_owner_counts(session)`.
- PR 3: the administrator path of `share_setup` / `unshare_setup` and the material equivalents
  that spec 011 provides for the command of REQ-GR-100, with the stricter condition "owner is
  deactivated" checked in `administration`.

## `groups` (spec 011, PR 3)

Uses `list_groups_detail`, `make_manager`, `delete_group` of spec 011. New:
`has_active_manager(session, group_id) -> bool`.

## `app`

- `main.py`: `identity.include_protected(app, administration.router)`.
- `accounts.py`: commands `grant-admin` and `revoke-admin`; `list` shows the administrator
  column; every changing command calls `administration.record_command`.
- `ownership.py` and, with spec 011, `groups.py`: call `administration.record_command`.
