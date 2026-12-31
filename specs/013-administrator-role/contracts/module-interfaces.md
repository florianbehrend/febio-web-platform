# Module Interfaces: Administrator Role

Changes to public surfaces (`__init__.py`, `schemas.py`, `router.py`), ADR-006.

## `identity`

- `schemas.py`: `CurrentAccount` and `SessionView` gain `is_administrator` and
  `must_change_password`. `AccountRecord` gains both and `account_id`.
- `__init__.py`, new:

  ```python
  require_administrator(account = Depends(current_account)) -> CurrentAccount   # 403 otherwise

  # Core functions: take an account id and the caller's session, write no log event.
  account_by_sign_in_name(sign_in_name, *, session) -> AccountRecord      # AccountNotFound
  add_account(sign_in_name, display_name, password: SecretStr, *, session, temporary=False)
      -> AccountRecord
  account_records(*, session) -> list[AccountRecord]
  set_temporary_password(account_id, password: SecretStr, *, session) -> AccountChange
  set_permanent_password(account_id, password: SecretStr, *, session) -> AccountChange
  deactivate(account_id, *, session) -> AccountChange
  reactivate(account_id, *, session) -> AccountChange
  # AccountChange: account (AccountRecord), sessions_ended (int), role_removed (bool),
  #   changed (bool; False when the account was already in the asked state, REQ-AD-069)
  # AccountRecord also carries temporary_password_set_at
  grant_administrator(account_id, *, session) -> AccountChange
  revoke_administrator(account_id, *, session) -> AccountChange    # LastAdministrator
  find_account_record(account_id, *, session) -> AccountRecord | None   # no lock
  temporary_password_expires_at(set_at, settings) -> datetime | None    # REQ-AD-023
  LastAdministrator, PasswordChangeRequired                         # errors
  AccountIdNotFound, AccountDeactivated                             # errors of the core functions
  PASSWORD_CHANGE_OPERATION_IDS = frozenset({"getSession", "changePassword", "signOut"})
  ```

- The existing `create_account`, `set_password`, `deactivate_account`, `reactivate_account` and
  `list_accounts`, which take a sign-in name and open their own session, are **removed**. Both
  callers use the core functions: `administration` for the app, so an action there logs
  `administration_action` alone (REQ-AD-064) and `adminListAccounts` logs nothing
  (REQ-AD-068); and the commands in `app/accounts.py`, which open the session, write the record
  entry in it and log `account_command` after the commit (research R11). The tests that call
  the removed functions move to the core functions.
- `deactivate` removes the role and may raise `LastAdministrator`; both it and `reactivate` take
  the advisory lock before the account row lock. Account rows are locked with
  `with_for_update(key_share=True)` (research R4).
- `internal/dependencies.py`: `require_session` refuses with `PasswordChangeRequired` outside
  `PASSWORD_CHANGE_OPERATION_IDS` (research R7).

## `core`

- `errors.py`: `Problem` gains the optional member `code: str | None`, and `ProblemError` the
  optional argument `code`. It is left out of the answer when it is not set, so no existing
  answer changes. `PasswordChangeRequired` uses it with `"password_change_required"`
  (REQ-AD-021).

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

- `transfer_setups` and `transfer_materials` *(existing)* are reused and gain the optional
  keyword `actor: uuid.UUID | None = None`, the administrator who acts in the app. They do not
  use it yet; spec 014 writes it into the history entry of the transfer (REQ-CH-020). The
  command passes nothing.
- New, for the check of REQ-AD-030: `simulation_setup.setup_owner_state(*, session, setup_id)`
  and `materials.material_owner_state(*, session, material_id)`. Each returns
  `core.ownership.ItemOwner` (`name`, `owner_id`, `state`: active, deactivated, none, or
  predefined), or `None` when no such item exists. It locks the item row and then reads the
  owner's account row through `identity.account_active_state(*, session, account_id)`
  (`with_for_update(read=True)`, `FOR SHARE`; `None` for an unknown account), as
  `account_is_active` does for the target; the check of a source account and of the target
  use the same function. A reactivation of the owner (`FOR NO KEY UPDATE`) then waits until
  the transfer or the sharing has ended, so that no item of an account that is active again
  changes its owner (REQ-AD-030, REQ-AD-032). Two transfers do not block each other. The three
  functions take `lock: bool = True`; the preview and the refused entry pass `lock=False` and
  read without row locks (REQ-AD-068). `account_is_active` is built on `account_active_state`,
  so the command and the app guard the target the same way.
- New, for the preview and the overview: `count_setups(*, session, source)` and
  `count_materials(*, session, source)` with the `OwnerSource` of spec 006, and
  `setup_owner_counts(*, session)` and `material_owner_counts(*, session)`, the numbers per
  owner (`None` for items without an owner). `administration` joins them with
  `identity.account_records` to the deactivated owners of REQ-AD-033, because the feature
  modules do not read accounts.
- The setup and material views gain `owner_is_active` (REQ-AD-036), filled from
  `identity.account_summaries(account_ids)` (display name and active state in one query).
- PR 3: the administrator path of `share_setup` / `unshare_setup` and the material equivalents
  that spec 011 provides for the command of REQ-GR-100, with the stricter condition "owner is
  deactivated" checked in `administration`.

## `groups` (spec 011, PR 3)

Uses `list_groups_detail`, `make_manager`, `delete_group` of spec 011. New:
`has_active_manager(session, group_id) -> bool`.

## `app`

- `main.py`: `identity.include_protected(app, administration.router)`.
- `accounts.py`: commands `grant-admin` and `revoke-admin`; `list` shows the administrator
  column. Every command opens one `session_scope`, finds the account by sign-in name, calls the
  core function of `identity` and `administration.record_command` in that transaction, and
  logs `account_command` after the commit (research R11).
- `ownership.py` and, with spec 011, `groups.py`: call `administration.record_command`.
