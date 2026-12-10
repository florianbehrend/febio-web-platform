# Data Model: Resource Ownership

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Date**: 2026-12-07

Two existing tables gain an owner. Nothing else in the schema changes. The decisions behind
this are in [research.md](research.md) R1 and R2.

## Changed tables

### `setup` (module `simulation_setup`), migration `0009_setup_owner` — PR 1

| Column | Type | Null | Notes |
|---|---|---|---|
| `owner_id` | `uuid` | yes | FK `fk_setup_owner` → `account.id`, `ON DELETE RESTRICT`. `NULL` = no owner |

- Index `ix_setup_owner_id (owner_id)`.
- Existing rows: `owner_id` stays `NULL` (REQ-OW-006). The migration writes no data.
- Downgrade drops the index, the foreign key and the column.

### `material` (module `materials`), migration `0010_material_owner` — PR 2

| Column | Type | Null | Notes |
|---|---|---|---|
| `owner_id` | `uuid` | yes | FK `fk_material_owner` → `account.id`, `ON DELETE RESTRICT`. `NULL` = no owner, or predefined |

- Index `ix_material_owner_id (owner_id)`.
- Check `ck_material_predefined_has_no_owner`: `NOT (predefined AND owner_id IS NOT NULL)`
  (REQ-OW-005, REQ-OW-043).
- Existing rows: `owner_id` stays `NULL` (REQ-OW-006).

Both foreign keys are declared by table name in the ORM models (`ForeignKey("account.id",
…)`), like `setup.geometry_id`. Neither module imports `identity`'s models.

## Who owns what

| Item | `owner_id` | Who may read and copy | Who may change and delete |
|---|---|---|---|
| Setup created or duplicated by A | A | every signed-in user | A (REQ-OW-002, 003, 021) |
| Material created or copied by A | A | every signed-in user | A (REQ-OW-001, 003, 020) |
| Predefined material | `NULL` (enforced) | every signed-in user | nobody (REQ-OW-005, REQ-SI-037) |
| Item from before this feature | `NULL` | every signed-in user | nobody, until transferred (REQ-OW-006, 022) |
| Item of a deactivated account D | D | every signed-in user | nobody: D cannot sign in (REQ-OW-044, research R2) |

The owner is set only from the signed-in session on create, copy and duplicate (REQ-OW-004),
and is changed only by the transfer command. No API operation writes it.

## State transitions of an item's owner

```text
              create / copy / duplicate by A
   (none) ───────────────────────────────────────▶ owned by A
                                                     │
   migration (existing rows)                         │ transfer --from A --to B
   ───────────────────────▶ no owner                 │ transfer --item ID --to B
                               │                     ▼
                               └── transfer ───▶ owned by B
                                   --unowned
                                   --to B
```

- There is no transition back to "no owner", and none on account deactivation: the item stays
  owned by the deactivated account until it is transferred (REQ-OW-044).
- Predefined materials never leave "no owner" (database check + `WHERE NOT predefined`).

## Values in API responses

`SetupSummary`, `SetupDetail` and `MaterialView` gain these fields. They are computed per
request, not stored:

| Field | Type | Value |
|---|---|---|
| `owner_display_name` | `string \| null` | `account.display_name` of `owner_id`; `null` when `owner_id` is `NULL` (REQ-OW-013) |
| `may_change` | `boolean` | `owner_id = <signed-in account>` (REQ-OW-014). Always `false` for predefined and unowned items |

Never returned: `owner_id` or the owner's sign-in name (REQ-OW-050). Copy and duplicate
responses describe the new item, so `may_change` is `true` there.

## Validation rules

| Rule | Where | Requirement |
|---|---|---|
| A request body with an `owner`, `owner_id` or other unknown field is refused with 422 | Pydantic `extra="forbid"` on every input schema (already set on `SetupNameInput`, `SetupDuplicateInput`, `MaterialInput`, `PartUpdate`, the load and contact inputs) | REQ-OW-004 |
| A change to an item the caller does not own is refused with 403, and nothing is written | `lock_*_for_change` under the row lock | REQ-OW-020 to 022, 024 |
| A missing setup, part, contact or material answers 404 before the owner check | the service, before `NotSetupOwner` / `NotMaterialOwner` | REQ-OW-023 |
| The transfer target exists and is active; the source account exists; `--item` names a setup or a user material | `app.ownership`, before any update | REQ-OW-042, 043 |

## Concurrency and consistency

The rule of spec 003 ("every service function that changes a setup locks the setup row
first") is extended: **after locking, it checks the owner, before it reads or writes anything
else.** A transfer is an `UPDATE` of the same rows, so a change and a transfer to the same item
run one after the other in either order (REQ-OW-024):

- change first, then transfer: the change was made by the owner at that moment; the transfer
  then moves the changed item;
- transfer first: the change sees the new owner and is refused.

Duplicating a setup locks the source only to read it consistently. Its owner is not checked
(REQ-OW-011), and the copy gets `owner_id = actor`.
