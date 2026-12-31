# Data Model: History of Changes for Setups and Materials

**Feature**: [spec.md](spec.md) · **Research**: [research.md](research.md)

PostgreSQL 17, SQLAlchemy 2.0, Alembic. Both tables are new.

## Tables

### `setup_history` (`simulation_setup`) — PR A

| Column | Type | Rules |
|--------|------|-------|
| `seq` | bigint identity, PK | Order of entries; the paging cursor (research R8) |
| `setup_id` | uuid, not null, FK `setup.id` `ON DELETE CASCADE` | REQ-CH-061; index `(setup_id, seq DESC)` |
| `version` | integer, not null | The setup's version after the change, or its current version for entries that do not raise it (research R4); `CHECK (version >= 1)` |
| `kind` | text, not null | One of the kinds of research R5 (check constraint) |
| `source` | text, not null | `request`, `processing`, `administrator` or `system` (check constraint) |
| `account_id` | uuid, null, FK `account.id` | The account the change is recorded for. Always null for `system` (`CHECK (source <> 'system' OR account_id IS NULL)`); null for `administrator` when a server command acted, the administrator's account when one acted in the app (spec 013) |
| `changes` | jsonb, not null, default `[]` | List of changes (below) |
| `created_at` | timestamptz, not null | Time of the change |

### `material_history` (`materials`) — PR B

As `setup_history`, with `material_id` FK `material.id` `ON DELETE CASCADE`. Predefined
materials never get a row (REQ-CH-044).

No table has an update path in the code. Rows leave by the cascade, and in one more case: the
step that takes a refused upload back deletes the entry of that upload while it is still the
item's latest entry (REQ-CH-009, REQ-CH-051, research R6).

## A change (`changes[]`)

| Key | Type | Meaning |
|-----|------|---------|
| `field` | string | Code from the list below |
| `subject` | object of strings | Names as they were at the time (REQ-CH-004); `{}` for inputs of the item itself |
| `old` | number, string, boolean, list of strings, object of numbers (a vector `{x, y, z}`), or null | Value before; null = absent |
| `new` | same | Value after; null = absent |
| `unit` | string or null | Unit code of the input screen (REQ-CH-003) |

## Field codes

Setups (REQ-CH-010, REQ-CH-012 to REQ-CH-015, REQ-CH-020 to REQ-CH-022):

| `field` | `subject` | Values | Written by |
|---------|-----------|--------|------------|
| `setup.name` | – | string | `renameSetup` |
| `setup.source` | – | new: name of the original | `duplicateSetup` (kind `duplicated`) |
| `geometry.pending_file` | – | old: failed upload replaced or removed, or null; new: uploaded file name, or null when removed | `uploadSetupGeometry`, `dismissGeometryImport` |
| `geometry.file` | – | file names of the setup's geometry | import job (kind `geometry_imported`) |
| `geometry.parts` | – | numbers of parts | import job (kind `geometry_imported`) |
| `geometry.removed_assignments`, `…_fixations`, `…_movements`, `…_forces`, `…_contacts` | – | old: number removed, new: 0 | import job |
| `geometry.import_failed` | `file` | old and new: null | import job, for a failure it reports itself (kind `geometry_import_failed`) |
| `part.name` | `part` (old name) | string | `updatePart` |
| `part.mesh_size` | `part` | number, unit `mm` | `updatePart` |
| `part.material` | `part` | material names | `assignPartMaterial`, `removePartMaterial` |
| `part.material_values` | `part`, `material` | versions of the library material the copy was taken from | `assignPartMaterial` with the material the part already has, when its library values changed since the copy |
| `part.fixation` | `part` | list of fixed directions | `setPartFixation`, `removePartFixation` |
| `part.movement` | `part` | vector `{x, y, z}`, unit `mm` | `setPartMovement`, `removePartMovement` |
| `part.force` | `part` | vector `{x, y, z}`, unit `N` | `setPartForce`, `removePartForce` |
| `contact` | `part_a`, `part_b` | old/new: "present" or null | `createContact`, `deleteContact` |
| `contact.friction` | `part_a`, `part_b` | number | `createContact`, `updateContact` |
| `owner` | – | display names | ownership transfer (kind `owner_transferred`) |
| `sharing` | `group` | old/new: "shared" or null | share, take back, group deleted |

Materials (REQ-CH-011): `material.name`, `material.model`, `material.density` (unit
`kg/m3`), `material.parameter` with `subject = {"parameter": "<name>"}`, where the name is the
field name of the API (for example `c10_mpa`), and the parameter's unit,
`material.hardness` (unit `Shore A`), `material.source` (kind `copied`), `owner`, `sharing`.

When the model of a material changes, its values are recorded as `material.model`, one
`material.parameter` with `new = null` per parameter that the new model does not have, and one
with `old = null` per parameter that the old one did not have.

A later feature that adds an input to the version of a setup adds its code here and its label
in the frontend (REQ-CH-010, REQ-CH-091).

The frontend shows a vector with the formatter of the input screen: as a direction and a size
when it is along an axis, otherwise as its three components.

`geometry.pending_file`, `geometry.file` and `geometry.parts` are written also when old and new
are equal, because the stored data changed. `part.material_values` is written only when the
copy in the part changed (research R3).

## Rules

- A `changed` entry has at least one change and a version one above the previous entry that
  raised the version.
- `created`, `duplicated` and `copied` are the first entry of an item, with version 1, written
  with `repo.record` (research R4), never with `touch`.
- `baseline` is the first entry of an item that existed before the migration (research R7).
- Entries of kind `shared`, `unshared`, `owner_transferred`, `geometry_import_failed` and
  `baseline` carry the item's current version and do not change it.

## Migrations

| File | PR | Content |
|------|----|---------|
| `NNNN_setup_history.py` | A | `setup_history`, its index, one `baseline` row per existing setup |
| `NNNN_material_history.py` | B | `material_history`, its index, one `baseline` row per existing user material |

`NNNN` is the next free number on `main` when the PR is opened. Each has a working `downgrade`
that drops the table.
