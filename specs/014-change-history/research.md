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

**Decision**: `repo.touch(setup, actor, source, changes, kind="changed")` of spec 011 (its
research R6) gains the required argument `changes: Sequence[Change]` and the optional `kind`.
It raises the version, sets `last_changed_by`, inserts the entry in the same session and
returns the entry's `seq`. It refuses an empty `changes` with an error. The material service
gets the same function where it raises `version` today.

Whether an item changed is decided by the service function from the **stored data**, before it
calls `touch`: nothing stored changed, no call (REQ-CH-006). The values of an entry are only
what is shown, so they can be equal although the data changed. Two helpers in `core/history.py`
keep that apart:

- `changed(field, old, new, …)` returns `None` for equal values. It is for inputs whose shown
  value is the stored value (a name, a mesh size, a friction).
- `change(field, old, new, …)` always returns a change. It is for the three cases where the
  stored data changes behind equal shown values: a part's material replaced by the current
  library values of the same material (`part.material_values`, old and new: the version of the
  library material the copy was taken from); an upload (`geometry.pending_file`, also with the
  same file name); a finished import (`geometry.file` and `geometry.parts`, also when both are
  as before).

`assign_material` writes the copy and calls `touch` on every call today, also when the part
already holds the current values. With this feature it first compares the stored copy, the
source material and its version with the library material. When all three are equal it changes
nothing: no version, no entry (REQ-CH-006, REQ-CH-012).

**Rationale**: REQ-CH-001 and REQ-CH-008 hold by construction: the version cannot rise without an
entry, and both are in the transaction of the change. A service function that forgets the
argument does not type-check, and one that changed data but built no change fails loudly
instead of leaving the version where it was, which would let a colleague's outdated save pass
the version check of spec 011.

**Alternatives**: Database triggers on every input table: cannot know the acting account, the
subject names or which changes belong to one request. An SQLAlchemy session event that diffs
dirty objects: hidden, hard to test, and wrong for the copy of a material stored with an
assignment.

**Coordination with spec 011, PR 1**: "no change, no version" (REQ-CH-006) must already hold for
the version. If PR 1 raises the version on every accepted request, the first task of this
feature changes that and its tests.

## R4 Entries that do not raise the version

**Decision**: A second function `repo.record(item, kind, actor, source, changes)` inserts an entry
with the item's current version. It is used for: the first entry of a new item (`created`,
`duplicated`, `copied`, at version 1), sharing and taking a sharing back, ownership transfer, a
failed geometry import, and the "history starts here" entry. It refuses an empty `changes`
except for the kinds `created` and `baseline`, which have none. A first entry is never written
through `touch`, which would raise the first version to 2.

A transfer locks the selected items (`SELECT … FOR UPDATE`, in the order of their ids) and reads
each item's owner under that lock, so two transfers at the same time record "A → B" and then
"B → C". An item that already has the new owner is left as it is and gets no entry
(REQ-CH-020).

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
`geometry_import_failed` with `geometry.import_failed` (the file name) through `repo.record`.

Both request operations raise the version today (`repo.touch`) and keep doing so, so the check of
R12 holds for them. The upload and the finished import always write their entry, also with
equal file names and part counts (R3).

**An upload that is taken back.** Spec 011 (research R6) commits the pending file and the new
version first and submits the import job afterwards; when the queue is unavailable (503), a
second transaction resets the pending file and restores the earlier version, provided no other
change came in between. That same step deletes the entry of the refused upload, by the `seq`
that `touch` returned. It is the one place that deletes a single entry (REQ-CH-009,
REQ-CH-051); the architecture test names it as the only exception. Without it the entry would
stay, and the next change would write a second entry with the same version.

"No other change came in between" means: the upload's entry is still the item's latest entry
(no entry with a higher `seq`). Comparing the version alone is not enough, because a sharing or
a transfer (R4) records an entry without raising the version. Example: the upload sets version
6 and writes entry 100, a sharing writes entry 101 at version 6, then the queue answers 503.
With the version check alone, the version would go back to 5 while entry 101 says 6, and the
next change would write version 6 a second time. So `remove_upload_entry(setup, seq)` deletes
the entry only while no later entry exists and returns whether it did; the step restores the
version only then. PR A uses this condition in place of the version comparison of spec 011.
When any entry came in between, the version is not restored and the upload's entry stays,
followed by the entries that came after it.

**A failed import.** The entry is written by the import job where it catches the failure of the
import itself (`GeometryImportError` and the errors of writing the parts). A lost worker and a
job time limit are set by `jobs`, and the waiting limit of an upload is only derived when the
setup is read (`import_state.py`); no import code runs then, so they get no entry
(REQ-CH-015). The entry carries the file name and no reason: the reason stays what the import
state of spec 003 shows.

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
`limit` defaults to 50, maximum 200. `after_version=n` returns exactly the entries with
`version > n`; `changes_since` of R9 counts the same set. An entry of R4 (a sharing, a
transfer) carries the version the item had, so it belongs to "since n" only when a later
change raised the version before it.

**Rationale**: Keyset paging stays correct while entries are added (REQ-CH-040, SC-004). One
index `(item_id, seq DESC)` serves both queries.

**Alternatives**: Offset paging: skips or repeats entries when a colleague saves meanwhile.

## R9 The refusal of REQ-GR-053

**Decision**: The 412 body of spec 011 gains `changes_since` (integer): the number of entries
with a version above the one the request named (the set of R8). The stale-version banner of spec
011 shows "Show what changed" when it is above zero and loads them with `after_version`.

**Rationale**: REQ-CH-045, REQ-CH-074. A count keeps the refusal small; the entries come from the
normal read operation.

## R10 Sharings removed when a group is deleted

**Decision**: `groups` gains `before_group_delete(lock_items, record)`. `simulation_setup` and
`materials` register the pair at import. Inside the transaction of the deletion `groups` calls,
in this order:

1. every `lock_items(session, group_id)`: the feature locks its items that are shared with the
   group, in the order of their ids;
2. the lock on the group row (spec 011, research R9);
3. every `record(session, group_id, group_name, actor_id | None)`: the feature reads the
   sharings again, locks every item it finds (`FOR UPDATE`, in the order of their ids; the rows
   of step 1 are already held) and records one `unshared` entry per item with the item's
   version, which the lock keeps current;
4. the deletion of the group.

**Lock order**: items first, then the group, the same order as sharing an item (which locks the
item and then refers to the group). If the deletion locked the group first and the items in
the callbacks, a deletion and a sharing at the same moment could each hold one lock and wait
for the other.

A sharing waits for the group row only while its transaction is open. A sharing that commits
between step 1 and step 2 is therefore not blocked, and its item was not locked in step 1. Step
3 finds it, because it reads the sharings after the group lock, and locks it before recording.
Locking an item after the group cannot deadlock here: the only change that holds an item lock
and then waits for the group row is a sharing that adds a new sharing with this group, and the
item is already shared with it. A sharing that has not committed by step 2 waits for the group
row and fails when the group is gone, so it needs no entry.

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
An entry can declare `always_records=True` with the requirement that makes it record every
accepted call. Only `uploadSetupGeometry` does (REQ-CH-013): its unchanged call expects exactly
one new entry again; the outsider still expects none (REQ-CH-090). `assignPartMaterial` does
not: sent again while the library material is unchanged, it changes no stored data (R3).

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
