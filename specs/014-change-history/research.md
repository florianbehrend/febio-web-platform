# Research: History of Changes for Setups and Materials

**Feature**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Decisions R1–R15. Each has the decision, the reason and what was considered instead. No new
library is needed, so there is no new ADR.

## R1 Where the history lives

**Decision**: Each feature owns its history table: `setup_history` in `simulation_setup` and
`material_history` in `materials`, each with a foreign key to its item and `ON DELETE CASCADE`.
Code that both need (the entry and change types, the cursor, the response schema) is pure and
lives in `core/history.py`, like `core/ownership.py`.

**Rationale**: It is the pattern of the sharing tables of spec 011 (its research R2). The cascade
gives REQ-CH-061 without code. `materials` may not import another feature module (AGENTS.md), so
a shared feature module is not possible for it.

**Alternatives**: One `history` module with one table and an `item_kind` column: no foreign key
to the item, so deleting needs code in every delete path, and the module would sit below
`materials` only as a new layer. A generic audit table in `core`: `core` holds no tables today.

## R2 What a change stores

**Decision**: An entry has a JSON list of changes. Each change is
`{field, subject, old, new, unit}`:

- `field`: a stable code from a fixed list, for example `part.mesh_size` (data-model.md).
- `subject`: the names needed to say what the input belongs to, as they were at that time, for
  example `{"part": "Housing"}` or `{"part_a": "Housing", "part_b": "Seal"}`; empty for inputs
  of the item itself.
- `old`, `new`: JSON values (number, string, boolean, list of strings, or null for "absent").
- `unit`: the unit code of the input screen or null.

The frontend turns `field` and `subject` into the words of the input screens, and formats the
values with the formatter those screens use.

**Rationale**: The words of the input screens live in the frontend. Storing codes keeps one
source for them (SC-005) and lets wording change without touching stored entries. Names are
stored as text, so an entry stays readable after a rename or a deletion (REQ-CH-004).

**Alternatives**: Store finished English sentences: fixed forever, and the backend would need a
copy of every label. Store ids and resolve names when reading: fails for deleted parts and
contacts, and shows today's name for an old change.

## R3 One place writes entries that raise the version

**Decision**: `repo.touch(setup, actor, source, changes)` of spec 011 (its research R6) gains the
required argument `changes: Sequence[Change]`. It raises the version, sets `last_changed_by` and
inserts the entry in the same session. With an empty `changes` it does nothing: no version, no
entry. The material service gets the same function where it raises `version` today.

**Rationale**: REQ-CH-001 and REQ-CH-008 hold by construction: the version cannot rise without an
entry, and both are in the transaction of the change. A service function that forgets the
argument does not type-check.

**Alternatives**: Database triggers on every input table: cannot know the acting account, the
subject names or which changes belong to one request. An SQLAlchemy session event that diffs
dirty objects: hidden, hard to test, and wrong for the copy of a material stored with an
assignment.

**Coordination with spec 011, PR 1**: "no change, no version" (REQ-CH-006) must already hold for
the version. If PR 1 raises the version on every accepted request, the first task of this
feature changes that and its tests.

## R4 Entries that do not raise the version

**Decision**: A second function `repo.record(item, kind, actor, source, changes)` inserts an entry
with the item's current version. It is used for: sharing and taking a sharing back, ownership
transfer, a failed geometry import, and the "history starts here" entry.

**Rationale**: REQ-GR-026 and the state table of spec 011 say that sharing and transfer never
raise the version; REQ-CH-016 lists these entries.

## R5 Kinds and sources

**Decision**: `kind` is one of `created`, `duplicated`, `copied`, `changed`, `geometry_imported`,
`geometry_import_failed`, `owner_transferred`, `shared`, `unshared`, `baseline`. `source` is one
of `request`, `processing`, `administrator`, `system`. `account_id` is always null for `system`. For
`administrator` it is null when a server command acted and holds the administrator's account
when an administrator acted in the app (spec 013); the mark "by an administrator" comes from
`source` in both cases.

**Rationale**: The screen needs the kind for its wording and the source for its mark
(REQ-CH-071). The administrator commands run without a signed-in account, so their entries
name none. The database refuses an account only for `system`
(`source <> 'system' OR account_id IS NULL`), so the in-app actions of spec 013 need no schema
change.

## R6 Geometry upload and import

**Decision**: An upload does not change the setup's geometry: it stores a pending file, and the
earlier geometry stays until the import has finished (REQ-SI-018). The history follows that. The
upload request writes a `changed` entry with `geometry.pending_file` (old: the failed upload it
replaces, or absent; new: the uploaded file name). Removing a failed upload
(`dismissGeometryImport`) writes a `changed` entry with `geometry.pending_file` (old: the file
name; new: absent); with nothing to remove it writes nothing, as today. The import job, when it
has written the parts, writes one `geometry_imported` entry with `geometry.file` (old and new
file name), `geometry.parts` (count before and after) and one change per kind of removed input
with the number removed (`geometry.removed_assignments`, `…_fixations`, `…_movements`,
`…_forces`, `…_contacts`), only where the number is above zero. `source = processing`,
`account_id = requested_by` (spec 011, research R7). A failed import writes
`geometry_import_failed` with `geometry.import_failed` (the file name and the reason code)
through `repo.record`.

Both request operations raise the version today (`repo.touch`) and keep doing so, so the check of
R12 holds for them.

**Rationale**: REQ-CH-013 to REQ-CH-015, REQ-CH-017. Listing every part would make one entry as
long as the part list and adds nothing the part list does not show.

## R7 Items that exist at deploy time

**Decision**: The migration inserts one `baseline` entry per existing setup and per existing user
material, with the item's version, `created_at = now()`, no account and `source = system`.

**Rationale**: REQ-CH-030. Done in the migration, it cannot be forgotten at deploy and needs no
start-up code.

## R8 Reading: paging and "since my version"

**Decision**: `GET …/history?limit=&cursor=&after_version=`. Entries have a `bigint` identity
`seq`; the order is `seq DESC`; the cursor is the last `seq` of the page (keyset paging).
`limit` defaults to 50, maximum 200. `after_version=n` returns only entries with `version > n`
and also the entries of R4 written after the last entry of version `n`.

**Rationale**: Keyset paging stays correct while entries are added (REQ-CH-040, SC-004). One
index `(item_id, seq DESC)` serves both queries.

**Alternatives**: Offset paging: skips or repeats entries when a colleague saves meanwhile.

## R9 The refusal of REQ-GR-053

**Decision**: The 412 body of spec 011 gains `changes_since` (integer): the number of entries
after the version the request named. The stale-version banner of spec 011 shows "Show what
changed" when it is above zero and loads them with `after_version`.

**Rationale**: REQ-CH-045, REQ-CH-074. A count keeps the refusal small; the entries come from the
normal read operation.

## R10 Sharings removed when a group is deleted

**Decision**: `groups` gains `before_group_delete(callback)`. `simulation_setup` and `materials`
register a callback at import. `groups` calls the callbacks inside the transaction of the
deletion, before it deletes the group, with the session, the group's id and name, and the acting
account or `None` for the command. Each callback records one `unshared` entry per item of its
feature that is shared with the group.

**Rationale**: REQ-CH-022. Today the sharings disappear by cascade, so no feature code runs.
`groups` is below the features and cannot call them; a registered callback keeps that direction,
like `register_job_type` in `jobs`.

**Alternatives**: Let `app` (the composition root) orchestrate the deletion: the group router
lives in `groups`. Replace the cascade by feature code only: a forgotten feature would leave
orphaned sharings.

## R11 Account names in entries

**Decision**: Entries store `account_id`. The read operation resolves display name and active
state for the accounts of one page with one call to the public surface of `identity`.

**Rationale**: REQ-CH-042. Display names cannot change in the app today, so storing them would
only add a copy. Sign-in names are never read.

## R12 The CI check

**Decision**: Every entry of `ITEM_WRITE_REQUESTS` in `backend/tests/ownership_requests.py` gains
`history=`: the field codes the call must record, or `history=NO_HISTORY` with a reason
(deletions of the item, mesh and run operations). A contract test fails for an entry without
it. An integration test sends each request with a changed value and compares the item's history
before and after; then sends it again unchanged and as an outsider and expects no new entry.

**Rationale**: REQ-CH-090, REQ-CH-091. It reuses the table that already lists every write
operation (REQ-OW-061), so a new operation cannot be added without declaring its entry.

## R13 Screens

**Decision**: One shared component `features/shared/history-panel` shows the entries; the setup
screen and the material library open it in a side sheet. Labels come from
`features/shared/history-labels.ts`, a typed map from `field` code to a function that returns
the words. An unknown code shows the code itself, so a newer backend never breaks an older
frontend. Old and new value are shown as "old → new" with the words "was" and "now" for screen
readers, not by colour (REQ-CH-076).

**Rationale**: One component gives both item kinds the same behaviour and one set of tests.

## R14 Size and speed

**Decision**: No limit on entries per item; one index per table. An entry is a few hundred
bytes. A setup edited 50 times a day for a year has about 18,000 entries, under 10 MB.

**Rationale**: REQ-CH-060, SC-004. Reading a page uses the index and never counts all rows; the
count of R9 is bounded by the entries after one version.

## R15 Delivery

**Decision**: Two pull requests on this plan.

1. **PR A** (User Stories 1 and 2, and the geometry part of User Story 4): `core/history.py`,
   `setup_history`, entries for every setup
   input and the geometry import, the read operation, `changes_since`, the history panel and
   "Show what changed". Needs PR 1 of spec 011 (version) on `main`.
2. **PR B** (User Story 3 and the rest of User Story 4, closes the implementation issue):
   `material_history`,
   ownership-transfer and sharing entries, the group-deletion callback. Needs PR 2 and PR 3 of
   spec 011 for the sharing entries; the transfer and material parts do not.

**Rationale**: PR A alone answers the question of the issue for setups, where shared editing
happens most. The split follows the dependencies on spec 011.
