# Data Model: Groups and Shared Editing

**Feature**: [spec.md](spec.md) · **Research**: [research.md](research.md)

PostgreSQL 17, SQLAlchemy 2.0, Alembic. Every table and column below is new unless marked
*(existing)*.

## Tables

### `setup` *(existing, `simulation_setup`)* — PR 1

| Column | Type | Rules |
|--------|------|-------|
| `version` | integer, not null, default 1 | `CHECK (version >= 1)`. Raised by `repo.touch` on every change (REQ-GR-050, REQ-GR-051) |
| `last_changed_by` | uuid, null, FK `account.id` | Account of the last change; null before this feature and for jobs submitted before the deploy (research R7) |
| `last_change_source` | text, null, `request` or `processing` | Whether the last change came from a request or from processing such as the geometry import (REQ-GR-051) |
| `updated_at` *(existing)* | timestamptz | Time of the last change, as today |

### `material` *(existing, `materials`)* — PR 1

| Column | Type | Rules |
|--------|------|-------|
| `version` *(existing)* | integer | Already raised on every change; now also the value of `ETag` |
| `last_changed_by` | uuid, null, FK `account.id` | As for `setup` |

### `account_group` (`groups`) — PR 2

Named `account_group` because `group` is an SQL keyword.

| Column | Type | Rules |
|--------|------|-------|
| `id` | uuid, PK | |
| `name` | text, not null | 1–80 characters after trimming (REQ-GR-002); unique index on `lower(name)` (REQ-GR-003) |
| `created_at` | timestamptz, not null | |

### `group_member` (`groups`) — PR 2

| Column | Type | Rules |
|--------|------|-------|
| `group_id` | uuid, FK `account_group.id` `ON DELETE CASCADE` | PK part |
| `account_id` | uuid, FK `account.id` | PK part; index on `account_id` for `groups_of(actor)` |
| `manager` | boolean, not null, default false | At least one `true` per group, checked under the group lock (REQ-GR-007, research R9) |
| `added_at` | timestamptz, not null | |

### `setup_share` (`simulation_setup`) — PR 2

| Column | Type | Rules |
|--------|------|-------|
| `setup_id` | uuid, FK `setup.id` `ON DELETE CASCADE` | PK part |
| `group_id` | uuid, FK `account_group.id` `ON DELETE CASCADE` | PK part; index for the group page |
| `shared_at` | timestamptz, not null | |

### `material_share` (`materials`) — PR 3

As `setup_share`, with `material_id` FK `material.id` `ON DELETE CASCADE`. A check in the service
(not the database) refuses predefined materials and materials without an owner (REQ-GR-023).

## Derived values per item and viewer

Computed in the item's service for each response (research R4, R8):

| Field | Value |
|-------|-------|
| `owned_by_me` | `owner_id == viewer` |
| `may_change` | `decide(...) in {OWNER, MEMBER}` and the item has an owner |
| `may_delete` | `decide(...) == OWNER` and the owner is active |
| `may_share` | `decide(...) == OWNER` and the owner is active and the item is not predefined |
| `shared_with` | `[{id, name}]` of the item's sharings, sorted by name |
| `version` | the item's version |
| `last_changed_by` | display name of `last_changed_by`, or null |
| `last_changed_at` | `updated_at` |

`MEMBER` means: `shared_group_ids ∩ groups_of(viewer) ≠ ∅`. Lists compute `groups_of(viewer)`
once per request and the sharings of all listed items in one query.

## Order of checks for a change to an item

Every operation of `ITEM_WRITE_REQUESTS` (research R12):

1. Validate the request body (422), as today.
2. Lock the item row; missing item or part/contact → 404 (REQ-OW-023).
3. Decide access (research R4). For `need=CHANGE`: outsider → 403 as today (REQ-GR-033). For
   `need=DELETE|SHARE`: outsider → 403 as today, member → 403 owner-only (REQ-GR-031, 032).
4. Compare `If-Match`: missing → 428 (REQ-GR-052), other version → 412 (REQ-GR-053). Not done
   for sharing (REQ-GR-026).
5. Apply the change, raise the version, set `last_changed_by` (REQ-GR-051).

## States

**Membership**: not a member → member (added by a manager) → manager (named by a manager) →
member (unnamed, unless last manager) → not a member (removed or left, unless last manager).
A deactivated account keeps its state (REQ-GR-012).

**Sharing**: not shared → shared (owner, REQ-GR-020) → not shared (owner, a manager of the group,
group deleted, or the administrator, REQ-GR-022, REQ-GR-008, REQ-GR-100). Ownership transfer
keeps it (REQ-GR-025). A copy starts not shared (REQ-GR-024).

**Version**: `n` → `n + 1` on every stored change by a request or a job; never on sharing,
transfer or reading.

## Migrations

| File | PR | Content |
|------|----|---------|
| `NNNN_item_version.py` | 1 | `setup.version`, `setup.last_changed_by`, `setup.last_change_source`, `material.last_changed_by` |
| `NNNN_groups_and_setup_share.py` | 2 | `account_group`, `group_member`, `setup_share` |
| `NNNN_material_share.py` | 3 | `material_share` |

`NNNN` is the next free number on `main` when the PR is opened; mesh generation (spec 009) already
uses `0013` and `0014` (research R16). Each has a working
`downgrade`.
