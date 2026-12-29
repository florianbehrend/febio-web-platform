# Module Interfaces: Administrator Role

Changes to public surfaces (`__init__.py`, `schemas.py`, `router.py`), ADR-006.

## `identity`

- `schemas.py`: `CurrentAccount` and `SessionView` gain `is_administrator` and
  `must_change_password`. `AccountRecord` gains both and `account_id`.
- `__init__.py`, new:

  ```python
  require_administrator(account = Depends(current_account)) -> CurrentAccount   # 403 otherwise

  # Core functions: take an account id and the caller's session, write no log event.
  add_account(sign_in_name, display_name, password: SecretStr, *, session, temporary=False)
      -> AccountRecord
  account_records(*, session) -> list[AccountRecord]
  set_temporary_password(account_id, password: SecretStr, *, session) -> int   # sessions ended
  set_permanent_password(account_id, password: SecretStr, *, session) -> int
  deactivate(account_id, *, session) -> tuple[int, bool]   # sessions ended, role removed
  reactivate(account_id, *, session) -> AccountRecord
  grant_administrator(account_id, *, session) -> AccountRecord
  revoke_administrator(account_id, *, session) -> AccountRecord    # LastAdministrator
  LastAdministrator, PasswordChangeRequired                         # errors
  PASSWORD_CHANGE_OPERATION_IDS = frozenset({"getSession", "changePassword", "signOut"})
  ```

- The existing `create_account`, `set_password`, `deactivate_account`, `reactivate_account` and
  `list_accounts` keep their signatures (sign-in name, own session) and stay the wrappers for
  the commands: each finds the account by sign-in name, calls the core function and logs
  `account_command` (REQ-AU-063), as today. `administration` calls only the core functions, so
  an action in the app logs `administration_action` alone (REQ-AD-064) and `adminListAccounts`
  logs nothing (REQ-AD-068).
- `deactivate` removes the role and may raise `LastAdministrator`; both it and `reactivate` take
  the advisory lock before the account row lock (research R4).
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
