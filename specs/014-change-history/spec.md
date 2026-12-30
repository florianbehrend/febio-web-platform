# Feature Specification: History of Changes for Setups and Materials

**Feature Branch**: `014-change-history` (spec number 014: 012 is used by two open pull requests
and 013 by the administrator role, pull request 150)

**Created**: 2026-12-29

**Status**: Draft

**Input**: User description: "Issue #132: a history of changes per setup and per material: who
changed what and when. Builds on spec 011 (groups and shared editing; item versions, REQ-GR-050
to REQ-GR-055)."

## Clarifications

### Session 2026-12-29 (decisions before specifying, issue 132)

- Q: Can an earlier state be restored, or only viewed? → A: Only viewed. To go back, the user
  enters the old value again; that is a normal change with its own entry.
- Q: Who may see the history of a setup or a material? → A: Every signed-in user, as for the item
  itself. The history shows display names only.
- Q: How long is the history kept? → A: As long as the item. Entries have no time limit and are
  deleted together with the item.
- Q: How much detail does one entry show? → A: The input that changed, with its old and new
  value. A geometry replacement is one entry with the file names and the number of parts, not a
  list of every part.

## Overview

With spec 011 several members of a group edit the same setup or material. Each item shows only
who changed it last and when (REQ-GR-061). A designer who comes back to a shared setup cannot see
what a colleague changed, and a user whose change is refused because the item changed in the
meantime (REQ-GR-053) learns who changed it but not what.

This feature adds a **history** to every setup and every user material: one entry per change,
with the account, the time, the version the change produced, the inputs that changed and their
old and new values. The history is for reading. It does not restore anything.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See what changed in a setup (Priority: P1)

Anna and Bert share the setup "O-ring 12x2". Anna opens it after a week and sees "last changed
by Bert". She opens the history and reads: Bert set the friction of the contact
housing–seal from 0.05 to 0.1 on Tuesday and changed the mesh size of the seal from 0.2 mm to
0.1 mm on Wednesday.

**Why this priority**: This is the reason for the feature. Without it, shared editing leaves a
designer guessing what a colleague did.

**Independent Test**: As one user, change a mesh size, a material assignment, a movement and a
contact of a shared setup. As another user, open the history and find one entry per change with
the first user's display name, the time, the version, the input and the old and new value.

**Acceptance Scenarios**:

1. **Given** Bert changed the friction of a contact from 0.05 to 0.1, **When** Anna opens the
   history of the setup, **Then** the newest entry shows Bert's display name, the time, the new
   version, "friction of the contact Housing – Seal" and the values 0.05 and 0.1.
2. **Given** one request changed two inputs, for example a movement's direction and its size,
   **When** the history is shown, **Then** there is one entry with both changes.
3. **Given** a request saved an input with the value it already had, **When** the history is
   shown, **Then** there is no entry for it.
4. **Given** a part or a material named in an entry was renamed or deleted later, **When** the
   entry is shown, **Then** it still shows the name from the time of the change.
5. **Given** a setup with more entries than one page shows, **When** Anna scrolls or asks for
   the next page, **Then** older entries follow, newest first, down to the entry "created".
6. **Given** an outsider of the setup, **When** they open its history, **Then** they see the same
   entries as the owner, and no control to change anything.

---

### User Story 2 - See what changed since my version (Priority: P2)

Anna edits the movement of the housing while Bert changes a mesh size. Anna's save is refused:
the setup was changed by Bert a minute ago (REQ-GR-053). The message now offers "Show what
changed" and lists Bert's change, so Anna knows that it does not touch her input and repeats her
change after reloading.

**Why this priority**: The refusal of spec 011 tells the user who changed the item but not what.
With several editors this decides whether the user can simply repeat the change.

**Independent Test**: Open a setup in two browsers. Change one input in the first. Change another
input in the second and see the refusal with "Show what changed" listing exactly the first
browser's change.

**Acceptance Scenarios**:

1. **Given** Anna's screen has version 7 and the setup is at version 9, **When** her change is
   refused, **Then** the screen offers the entries of versions 8 and 9, newest first.
2. **Given** the change in between was made by processing (a geometry import), **When** the
   entries are shown, **Then** the entry says so and names the account whose upload started it.
3. **Given** Anna reloads the setup, **When** she opens the history, **Then** the same entries are
   at the top.

---

### User Story 3 - History of a material (Priority: P2)

Bert edits the shared material "NBR 70" and changes a Yeoh parameter. Anna, who uses the
material, opens it in the library and sees in its history which parameter changed, from which
value to which, with the unit.

**Why this priority**: Materials decide the result of a simulation. A changed parameter must be
traceable, but materials change less often than setups.

**Independent Test**: Change the name, the density and one model parameter of a user material in
separate saves. Open its history and find three entries with old and new values and units.

**Acceptance Scenarios**:

1. **Given** Bert changed the density of a material, **When** Anna opens the material's history,
   **Then** the entry shows the old and the new density with the unit shown on the input screen.
2. **Given** a material was created by copying another, **When** its history is opened,
   **Then** the oldest entry says "copied from" and the name of the original, and the history of
   the original is not included.
3. **Given** a predefined material, **When** it is opened, **Then** no history is offered,
   because it cannot change (REQ-SI-037).

---

### User Story 4 - Geometry, ownership and sharing in the history (Priority: P3)

Bert uploads a new geometry to the shared setup. The import runs in the background and replaces
the parts. Later the administrator transfers the setup to Anna, and Anna shares it with a second
group. Each of these shows in the history as one entry.

**Why this priority**: These changes are rare, but they change the item more than any single
input, so the history would be misleading without them.

**Independent Test**: Replace the geometry of a setup and wait for the import. Transfer the setup
with the administrator command. Share it with a group and take the sharing back. Find one entry
for the upload, one for the finished import, one for the transfer and two for the sharing.

**Acceptance Scenarios**:

1. **Given** Bert uploaded a new geometry file, **When** the history is shown, **Then** one entry
   names the uploaded file, made by Bert by a request. The setup's geometry is still the old
   one until the import has finished (REQ-SI-018).
2. **Given** the import finished and wrote the parts, **When** the history is shown, **Then** one
   entry states the old and the new file name of the geometry and the number of parts before
   and after, marked "by processing" and recorded for Bert (REQ-GR-051).
3. **Given** the import removed inputs that belonged to parts that no longer exist, **When** the
   entry is shown, **Then** it states how many material assignments, fixations, movements,
   forces and contacts were removed, without listing each.
4. **Given** the import failed, **When** the history is shown, **Then** an entry says that the
   import of the named file failed, and the setup's geometry and parts are not reported as
   changed.
5. **Given** a failed upload, **When** Bert removes it from the setup (REQ-SI-105), **Then** one
   entry says that the uploaded file was removed, with its file name.
6. **Given** ownership was transferred, **When** the history is shown, **Then** one entry names
   the old and the new owner by display name and says that an administrator did it.
7. **Given** the setup was shared with a group or a sharing was taken back, **When** the history
   is shown, **Then** one entry names the group and the acting account, with the version
   unchanged (REQ-GR-026).

---

### Edge Cases

- **Items that existed before this feature.** Their earlier changes are unknown. Their history
  starts with one entry "history starts here" at the version they had when the feature was
  deployed, with the time of the deployment and no account.
- **A duplicated setup or a copied material** starts a new history with "duplicated from" or
  "copied from" and the name of the original. The original's history is not copied.
- **A deleted item.** Its history is deleted with it and cannot be read afterwards.
- **A deleted part, contact, material or group** named in an entry: the entry keeps the name it
  had. The entry does not link to something that no longer exists.
- **A deactivated account** in an entry is shown by display name with the mark "deactivated", as
  in lists (REQ-GR-010).
- **Two accounts with the same display name** (spec 004 allows it) cannot be told apart in the
  history. This is accepted, as in spec 006.
- **A material assignment.** The setup's entry shows the names of the old and the new material.
  It does not list the parameters of the copy stored with the assignment (REQ-SI-048).
- **A library material is edited after it was assigned.** This is an entry of the material, not
  of the setups that use it; their copies do not change (REQ-SI-048).
- **A refused change** (not allowed, version too old, invalid value) writes no entry.
- **A change that fails halfway.** A change and its entry are stored together or not at all.
- **Mesh generation and simulation runs** are not inputs (REQ-GR-050) and have no entries. A run
  keeps its own snapshot of the setup (spec 010).
- **File names of uploaded geometry** come from the user. They are shown as plain text.
- **Very long values**, for example a name of 100 characters, are shown in full; the screen wraps
  them.
- **A setup with thousands of entries** is read page by page; opening the history never loads all
  entries at once.

## Requirements *(mandatory)*

### Functional Requirements

**What is recorded**

- **REQ-CH-001**: When the version of a setup or a user material rises (REQ-GR-051), the system
  shall store one history entry for that item with the account the change is recorded for, the
  time, the new version, whether the change was made by a request or by processing, and the
  changes it made.
- **REQ-CH-002**: Each change in an entry shall name the input that changed, in the words of the
  input screens (for example "mesh size of Housing"), and its old and new value. A value that
  did not exist before or does not exist afterwards is recorded as absent.
- **REQ-CH-003**: The system shall record numbers with the unit shown on the input screen
  (REQ-SI-040) and with the precision the user entered.
- **REQ-CH-004**: Where a change names a part, a contact, a material or a group, the entry shall
  keep the name it had when the change was made.
- **REQ-CH-005**: If a request changes several inputs of an item at once, then the system shall
  store one entry with all of these changes.
- **REQ-CH-006**: If a request changes nothing in the stored data of an item, so that the
  version does not rise, then the system shall store no entry. Whether something changed is
  decided from the stored data, not from the values an entry would show: a change that leaves
  the shown values equal still raises the version and gets an entry (REQ-CH-012 to REQ-CH-014).
- **REQ-CH-007**: When a setup or a user material is created, the system shall store a first
  entry "created". For a duplicated setup or a copied material the entry shall say so and name
  the original. The history of the original shall not be copied.
- **REQ-CH-008**: The system shall store a change and its entry together, so that neither exists
  without the other.
- **REQ-CH-009**: If a change is refused, then the system shall store no entry. If the system
  takes an upload back because its processing could not be started, then it shall remove the
  entry of that upload together with the upload, so that a refused upload leaves no entry. It
  shall do so, and restore the earlier version, only while the upload's entry is still the
  item's latest entry; if any entry was stored since, also one that does not raise the version
  (REQ-CH-020, REQ-CH-021), then the upload's entry and the version stay.

**Inputs covered**

- **REQ-CH-010**: The history of a setup shall cover every input of REQ-GR-050: its name, its
  geometry and parts (including part names), mesh sizes, material assignments, fixations,
  movements, forces and contacts, and every input that a later feature adds to the version of a
  setup.
- **REQ-CH-011**: The history of a material shall cover its name, model, density and every model
  parameter, including the hardness a material was created from (REQ-SI-043).
- **REQ-CH-012**: When a user assigns, replaces or removes the material of a part, the entry
  shall name the part and the old and new material by name, and shall not list the material's
  parameters. When a part's material is replaced by the current library values of the same
  material, the entry shall say that the values of that material were updated. If the part
  already holds the current library values of that material, then nothing changes and no entry
  is stored (REQ-CH-006).
- **REQ-CH-013**: When a user uploads a geometry file to a setup, the entry shall state the
  name of the uploaded file and, where the upload replaces a failed one that was still waiting,
  the name of that file. It shall not report the setup's geometry as changed, because the
  earlier geometry stays until the processing has finished (REQ-SI-018). Every accepted upload
  gets an entry, also when the file has the same name as the one it replaces.
- **REQ-CH-014**: When the processing of a geometry file writes the parts of a setup, the system
  shall store one entry, marked "by processing" and recorded for the account whose upload
  started it (REQ-GR-051). The entry shall state the old and the new file name of the setup's
  geometry, the number of parts before and after and how
  many material assignments, fixations, movements, forces and contacts the processing removed.
  It shall not list each part. Every finished processing gets an entry, also when the file name
  and the number of parts are the same as before.
- **REQ-CH-015**: If the processing of a geometry file reports a failure after the upload was
  recorded, then the system shall store one entry that says so and names the file, marked "by
  processing". A processing that ends without reporting (a lost worker, a time limit, or the
  waiting limit of an upload) gets no entry; the setup shows that state as before.
- **REQ-CH-016**: The system shall store no entry for mesh generation, for simulation runs, or
  for anything else that the version of REQ-GR-050 does not cover. The only entries that do
  not come with a new version are those of REQ-CH-015, REQ-CH-020 to REQ-CH-022 and REQ-CH-030;
  they carry the item's current version.
- **REQ-CH-017**: When a user removes a failed upload from a setup (REQ-SI-105), the system
  shall store one entry that names the removed file. If there was no failed upload to remove,
  then nothing changes and no entry is stored (REQ-CH-006).

**Ownership and sharing**

- **REQ-CH-020**: When ownership of an item is transferred (REQ-OW-040), the system shall store
  one entry with the old and the new owner by display name, marked as made by an administrator,
  with the item's version unchanged. The entry names no account when the server command did
  it, and the administrator's account when an administrator did it in the app (spec 013). If
  the item already has the new owner, then its ownership does not change and no entry is
  stored. The old owner is the one the item has when the transfer applies to it, so two
  transfers at the same time are recorded one after the other.
- **REQ-CH-021**: When an item is shared with a group or a sharing is taken back, the system
  shall store one entry with the group's name and the acting account, with the item's version
  unchanged (REQ-GR-026). Where an administrator did it, the entry shall be marked as made
  by an administrator; it names no account for the command of REQ-GR-100 and the
  administrator's account for an action in the app (spec 013).
- **REQ-CH-022**: When a group is deleted and items lose their sharing with it (REQ-GR-008), the
  system shall store the entry of REQ-CH-021 for each of these items, recorded for the account
  that deleted the group, or marked as made by an administrator (REQ-GR-100).

**Items that existed before**

- **REQ-CH-030**: For every setup and user material that exists when this feature is deployed,
  the system shall store one entry "history starts here" with the item's version at that
  moment, the time of the deployment and no account.

**Reading**

- **REQ-CH-040**: The system shall let every signed-in user read the history of every setup and
  every user material they can read, newest first, in pages.
- **REQ-CH-041**: The system shall let a client ask for the entries of an item with a version
  above a given one, so that a screen can show what changed since the version it holds.
- **REQ-CH-042**: The system shall show the account of an entry by display name only, with a
  mark while the account is deactivated, and shall never return a sign-in name (REQ-GR-110).
- **REQ-CH-043**: If the item does not exist or was deleted, then the system shall answer "not
  found", as for the item itself.
- **REQ-CH-044**: The system shall offer no history for predefined materials.
- **REQ-CH-045**: When the system refuses a change under REQ-GR-053, its answer shall state how
  many entries the item has with a version above the one the request named, so that a screen
  can offer them.

**No restore, no editing**

- **REQ-CH-050**: The system shall offer no operation that restores an item to an earlier
  version or that sets an input back from a history entry.
- **REQ-CH-051**: The system shall offer no operation that changes or deletes a single history
  entry. The only removal of a single entry is that of REQ-CH-009 for an upload the system takes
  back.

**Retention**

- **REQ-CH-060**: The system shall keep the entries of an item without a time limit while the
  item exists.
- **REQ-CH-061**: When an item is deleted, the system shall delete its history with it.

**Screens**

- **REQ-CH-070**: The setup screen and the material library shall offer "History" for every
  setup and user material, and the "last changed by" line of REQ-GR-074 shall open it.
- **REQ-CH-071**: The history shall list the entries newest first, each with the time, the
  display name, the version, a mark for entries made by processing or by an administrator, and
  its changes as "input: old value → new value" in words, with units.
- **REQ-CH-072**: The history shall load further entries when the user asks for them, and shall
  say when the oldest entry is reached.
- **REQ-CH-073**: While an item has only its first entry ("created", "duplicated from",
  "copied from" or "history starts here"), the history shall say that there are no changes yet.
- **REQ-CH-074**: If a change is refused under REQ-GR-053, then the screen of REQ-GR-075 shall
  offer "Show what changed" and list the entries made since the version the screen holds
  (REQ-CH-041).
- **REQ-CH-075**: The history shall show times in the user's local time, with the full date and
  time available for every entry.
- **REQ-CH-076**: The history shall not use colour alone to tell the old from the new value, and
  shall follow the accessibility and theme behaviour of spec 002 and the design language of
  spec 007. Entries shall be reachable and readable with the keyboard and a screen reader.
- **REQ-CH-077**: If the history cannot be loaded, then the screen shall say so, keep the item
  usable and offer to try again.

**Privacy and logs**

- **REQ-CH-080**: The history shall contain no passwords, session data or sign-in names, and no
  file content; of an uploaded file it shall contain only the file name.
- **REQ-CH-081**: The system shall keep writing the log events of specs 006 and 011 unchanged;
  the history does not replace them.

**Quality gates**

- **REQ-CH-090**: When CI runs, an automated check shall send every operation that must name a
  version (REQ-GR-052), except deletions of the item itself, once with a changed value, and
  shall fail unless the item's history has exactly one new entry made by a request, with the
  new version and the acting account, and none after a refused call. Sent a second time with
  the same values, an operation shall add no entry, except the upload, which records every
  accepted call (REQ-CH-013) and shall add exactly one entry again.
- **REQ-CH-091**: When CI runs and an operation of REQ-GR-052 has no declared history entry in
  the check of REQ-CH-090, CI shall fail and name the operation.
- **REQ-CH-092**: When CI runs, the tests for this feature shall run with the existing gates:
  lint, type checks, boundary checks, and coverage at or above 70% for backend and frontend.

### Key Entities

- **History entry**: One change of one setup or user material. Has the item, the version after
  the change, the time, the account it is recorded for (none for "history starts here" and for
  entries made with a server command), how it was made (by a request, by processing,
  by an administrator), and one or more changes. Entries are never changed and are deleted only
  with their item.
- **Change**: One input inside an entry, with a label in the words of the input screens, an old
  value and a new value, each possibly absent, with unit where the input has one. Names of
  parts, contacts, materials and groups are kept as they were.
- **Setup** and **Material** (specs 003, 006, 011): unchanged; each gains its history.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A designer finds out what a colleague changed in a shared setup since yesterday in
  under 30 seconds, without asking the colleague.
- **SC-002**: After a refused save, the user sees the changes made in between with one click.
- **SC-003**: In the automated checks, 100% of the operations that change an input of a setup or
  a material produce exactly one history entry, and 0% of the refused calls produce one.
- **SC-004**: The first page of the history of an item with 1,000 entries is shown within 2
  seconds.
- **SC-005**: Every entry of the test run shows the old and the new value in the same words and
  units as the input screen of that value.
- **SC-006**: No entry of the test run contains a sign-in name, a password or file content.

## Assumptions

- **View only.** Restoring a version and undoing a single change are out of scope (REQ-CH-050).
  They can build on the stored old values later.
- **The history follows the version of spec 011.** What raises the version gets an entry;
  ownership and sharing are the two additions. If a later feature adds an input to the version
  of a setup (REQ-GR-050), it also declares its history entry (REQ-CH-091).
- **Old values are stored as shown, not as a full copy of the item.** The history cannot rebuild
  an earlier version of a whole setup; a run's snapshot (spec 010) does that for the versions
  that were simulated.
- **Everyone reads the history**, because everyone reads the items (spec 006). If items become
  private later, the history follows the item.
- **Kept as long as the item.** Entries are small (a few values per change). There is no cleanup
  and no export in this version. Entries are personal data in the sense that they name who did
  what; they disappear with the item, and accounts are never deleted (spec 004).
- **Display names are shown as they are now**, not as they were at the time of the change;
  display names cannot be changed in the app today.
- **This spec replaces the assumption "no history of changes" of spec 011**, which carries a note
  that points here. REQ-GR-053 gains the number of REQ-CH-045 and REQ-GR-075 the action of
  REQ-CH-074; nothing else in spec 011 changes.
- **Administrator actions.** The transfer entry (REQ-CH-020) is written for the server command of
  REQ-OW-040 and, once spec 013 is approved, for the transfer in the app. The administration
  record of spec 013 is a separate list about administrator actions; this history is about
  items.
- **No notifications** about changes; the history is read when the user opens it.
- **Depends on** spec 011 (versions, "last changed by", the refusal of REQ-GR-053), spec 003
  (inputs of setups and materials), spec 006 (ownership), spec 002 and spec 007 (screens).
