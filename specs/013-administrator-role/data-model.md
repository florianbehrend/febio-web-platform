# Data Model: Administrator Role in the App

**Feature**: [spec.md](spec.md) · **Research**: [research.md](research.md)

PostgreSQL 17, SQLAlchemy 2.0, Alembic. Columns and tables below are new unless marked
*(existing)*.

## Tables

### `account` *(existing, `identity`)* — PR 1

| Column | Type | Rules |
|--------|------|-------|
| `is_administrator` | boolean, not null, default false | REQ-AD-001. `CHECK (NOT is_administrator OR is_active)`: a deactivated account is never an administrator (REQ-AD-005) |
| `must_change_password` | boolean, not null, default false | REQ-AD-020; cleared by `changePassword` and by the server command (REQ-AD-022, REQ-AD-024) |
| `temporary_password_set_at` | timestamptz, null | Set with `must_change_password`; null otherwise (`CHECK (must_change_password = (temporary_password_set_at IS NOT NULL))`); REQ-AD-023 |

### `administration_record` (`administration`) — PR 1

| Column | Type | Rules |
|--------|------|-------|
| `id` | bigint identity, PK | Order and paging cursor |
| `created_at` | timestamptz, not null | Time of the action |
| `actor_kind` | text, not null | `administrator` or `server_command` (check constraint) |
| `actor_account_id` | uuid, null, FK `account.id` | Null for `server_command` (`CHECK ((actor_kind = 'server_command') = (actor_account_id IS NULL))`) |
| `actor_name` | text, null | Display name at the time; null for `server_command` |
| `action` | text, not null | One of the action codes below (check constraint) |
| `target_kind` | text, not null | `account`, `setup`, `material`, `group` or `items` (several items of a transfer) |
| `target_id` | uuid, null | Null for `items` and when a refused request named nothing that exists |
| `target_name` | text, null | Name at the time (REQ-AD-061): display name, item name or group name, 1–200 characters |
| `details` | jsonb, not null, default `{}` | Numbers and second names, see below; never a password (REQ-AD-066) |
| `outcome` | text, not null | `done` or `refused` (check constraint) |
| `reason` | text, null | Reason code for `refused`; null for `done` (`CHECK ((outcome = 'refused') = (reason IS NOT NULL))`) |

Index on `id DESC` (the primary key serves it). No update or delete path (REQ-AD-063).

## Action codes and `details`

| `action` | `target_kind` | `details` | PR |
|----------|---------------|-----------|----|
| `account_created` | account | – | 1 |
| `temporary_password_set` | account | `sessions_ended` | 1 |
| `password_set_by_command` | account | `sessions_ended` | 1 |
| `account_deactivated` | account | `sessions_ended`, `role_removed` | 1 |
| `account_reactivated` | account | – | 1 |
| `administrator_granted`, `administrator_revoked` | account | – | 1 |
| `ownership_transferred` | setup, material or items | `source` (`item`, `account` or `no_owner`), `from_name`, `to_name`, `setups`, `materials` | 2 |
| `group_manager_named` | group | `account_name` | 3 |
| `group_deleted` | group | `setups`, `materials` (sharings lost) | 3 |
| `item_shared`, `item_unshared` | setup or material | `group_name` | 3 |

Reason codes for `refused`: `last_administrator`, `own_account`, `not_found`,
`target_deactivated`, `duplicate_sign_in_name`, `password_rule`, `predefined_material`,
`has_active_manager`, `not_a_member`, `owner_active`, `own_group`, `not_shareable`.

## Derived values

- **Active administrators**: `count(*) WHERE is_administrator` (the check constraint makes them
  active).
- **Group without an active manager** (REQ-AD-040): no row in `group_member` with
  `manager = true` whose account is active.
- **Deactivated owners with items** (REQ-AD-033): deactivated accounts with at least one setup or
  user material, with both counts; plus the counts of items with `owner_id IS NULL`, without
  predefined materials.
- **Temporary password expired** (REQ-AD-023): `must_change_password AND
  temporary_password_set_at < now() - TEMPORARY_PASSWORD_VALID_DAYS`.

## Order of checks for an administration operation

1. Session (`require_session`): not signed in → 401; must change password → 403 with
   `code: "password_change_required"` (REQ-AD-021).
2. Role (`require_administrator`): not an administrator → 403 (REQ-AD-007). No record entry;
   one log event (REQ-AD-067).
3. Validate the request body (422).
4. For changes of the role or the active state and for a temporary password: take the advisory
   lock, before any row lock on
   an account (research R4). Only then lock the account row. Account rows are always locked
   with `FOR NO KEY UPDATE`.
5. Check the rules of the action (own account, last administrator, target exists and is active,
   …). A refusal rolls back and writes a `refused` entry (research R9).
6. Apply the change and insert the `done` entry in the same transaction.

## States

**Role**: not an administrator → administrator (granted by an administrator or the command) →
not an administrator (revoked, or the account deactivated). Never the last one whose
password is not temporary (REQ-AD-004).

**Password**: normal → temporary (created or reset by an administrator in the app) → normal
(changed by the user, or set by the server command). A temporary password that is older than the
validity period no longer signs in; the state stays "temporary" until a new one is set.

## Migrations

| File | PR | Content |
|------|----|---------|
| `0016_administrator_role.py` | 1 | The three `account` columns with their checks; `administration_record` |

The number is the next free one on `main` when the PR is opened; it moves if another
migration is merged first. Working `downgrade`. PR 2 and
PR 3 need no migration: they only add action codes, which the migration of PR 1 already allows.
