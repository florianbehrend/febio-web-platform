# Feature Specification: Groups and Shared Editing

**Feature Branch**: `009-groups-and-shared-editing` (spec number 011: 009 is mesh generation, 010
simulation runs; the branch keeps its first name)

**Created**: 2026-12-18

**Status**: Draft

**Input**: User description: "Issue #91: groups of accounts. A setup or a material can be shared
with a group, and the members of that group may edit it, not only its owner. Builds on spec 006
(resource ownership)."

## Clarifications

### Session 2026-12-18 (design walk-through before specifying, issue 91)

- Q: Who creates groups and manages their members? → A: Any signed-in user, in the app. The
  creator becomes a group manager. Managers add and remove members, make other members managers
  or take that back, rename the group and delete it. Every member can leave. An administrator
  role inside the app is useful in general but is a separate issue (#131).
- Q: Can an account be in several groups, and can an item be shared with several groups? → A:
  Yes to both.
- Q: How does a manager pick the account to add, when spec 006 hides account identifiers and
  display names are not unique? → A: From a list of active accounts by display name. The
  platform may now show account identifiers, which are opaque; sign-in names stay private
  (REQ-OW-050 is relaxed for identifiers only). Two accounts with the same display name stay
  ambiguous, as spec 006 already accepts.
- Q: Does a person have to accept being added? Is anyone notified? → A: No. Members are added
  directly. There are no notifications; shared items simply appear in the member's lists.
- Q: What may a member of a group do with an item shared with that group? → A: Change
  everything inside it, including its name. Only the owner deletes it and decides with whom it is
  shared. Transfer of ownership stays with the administrator's command (spec 006).
- Q: Who shares an item, and with which groups? → A: Only its owner, in the app, and only with
  groups the owner belongs to.
- Q: Who may take a sharing back? → A: The owner, and also the managers of the group it is shared
  with, from the group's page. Adding a sharing stays with the owner.
- Q: Can predefined materials and items without an owner be shared? → A: No.
- Q: What happens to shared items whose owner's account is deactivated? → A: Members keep
  editing them. Deleting and sharing stay blocked until the administrator transfers the item.
  This amends REQ-OW-044.
- Q: Two members edit the same setup at the same time. Does the last change silently win? → A:
  No. Every change names the version of the item it was made on, and a change made on an older
  version is refused. This applies to every setup and material, shared or not.
- Q: Is the version kept per setup or per thing inside it? → A: One version per setup, covering
  everything inside it, and one per material. The setup is already the unit of consistency
  (REQ-SI-096).
- Q: What does the screen do when a change is refused for an old version? → A: It names who
  changed the item and when, keeps the typed values visible, and offers to reload, saying that
  the typed values are discarded. It does not merge.
- Q: Is there a history of changes? → A: No. Each item shows who changed it last and when. A
  history is a separate issue (#132).
- Q: What does an account outside the group hear when it tries to change a shared item? → A:
  Exactly what it hears today (REQ-OW-020, REQ-OW-021). A member who tries to delete or share
  gets its own message. Refusals never name groups.
- Q: Is a copy of a shared material, or a duplicate of a shared setup, shared too? → A: No. It
  belongs to whoever made it and is shared with nobody.
- Q: Who may see groups and their members? → A: Every signed-in user, by display name.
- Q: How do the screens tell the user's own items, now that members may change items they do not
  own? → A: Every item says whether the signed-in user owns it, may change it, may delete it and
  may share it, and lists the groups it is shared with. This replaces the spec 006 clarification
  of 2026-12-05 that took "may change" to mean "own".
- Q: Who may start, see and cancel simulation runs of a shared setup (issue #45)? → A: Everyone
  sees them. The owner and the members of a group the setup is shared with start runs and cancel
  any run of that setup. Only the owner deletes runs. (Changed on 2026-12-21: everyone who may
  change the setup deletes runs too.)
- Q: Where does sharing happen in the screens? → A: A "Share" action on the setup list, the
  setup screen and the material library, and a "Share with this group" action on the group's
  page that lists the user's own items not yet shared with that group.
- Q: How is a group repaired when its last manager's account is deactivated? → A: With a
  `groups` command on the server, like the ownership command of spec 006.

### Session 2026-12-21 (review of pull request 133, against specs 009 mesh generation and 010 simulation runs)

- Q: Which spec number does this feature have? → A: 011. Mesh generation is spec 009 and running
  a simulation is spec 010.
- Q: Does the version of a setup also cover its mesh and its runs? → A: No. The version covers the
  setup's inputs (spec 003): name, geometry and parts, mesh sizes, material assignments, loads and
  contacts. The mesh and the runs are results made from those inputs. Starting, deleting or
  dismissing a mesh generation and starting, cancelling or deleting a run name no version, and a
  finished mesh or run does not raise it. A geometry import does, because it writes parts.
- Q: May a member generate and delete the mesh of a shared setup? → A: Yes. A member may change
  the mesh sizes, so they must be able to make a new mesh and then start a run. This amends
  REQ-ME-060 of spec 009, which lets only the owner do it.
- Q: Who deletes runs? REQ-RN-050 of spec 010 lets everyone who may change the setup delete
  them, while the answer of 2026-12-18 said only the owner. → A: Everyone who may change the
  setup, owner and members, as in REQ-RN-050. This replaces the earlier answer, and spec 010
  needs no amendment for runs (REQ-GR-090).
- Q: The steps save field by field. Two quick saves would send the second with the version from
  before the first answer. → A: A screen sends the changes of one item one after the other, each
  with the version from the previous answer (REQ-GR-083).
- Q: The user's own geometry import raises the version. Does the screen then tell the user that
  they changed the setup? → A: No. When the last change was made by processing the same user
  started, the screen says that the processing finished, for example "The geometry you uploaded
  has been imported." When it was the same user in another tab, it says so instead of naming a
  person (REQ-GR-075).

## User Scenarios & Testing *(mandatory)*

The users are the product designers at the project partner ("user" below). They work in small
teams on the same component, for example the O-ring of one product. The administrator from
spec 004 runs the platform. Clients other than the screens are users too: scripts, and later
agents acting for a signed-in user.

The examples use Anna (owner), Bert (member of Anna's group "O-ring team"), Clara (signed in,
not in that group) and Dora (member of another group, "Materials team").

### User Story 1 - A change never silently overwrites someone else's change (Priority: P1)

Anna and Bert both have the O-ring setup open. Bert changes the friction of a contact. A minute
later Anna, who still sees the old value, changes the same contact. Today Anna's save would
quietly replace Bert's value. With this feature Anna's save is refused: the screen tells her
that Bert changed the setup a minute ago, keeps what she typed visible so she can note it, and
offers to reload.

**Why this priority**: Shared editing (User Story 3) is unsafe without it. It also protects a
single user working in two browser tabs, so it is delivered first, before groups exist.

**Independent Test**: Open the same setup in two sessions. Save a change in the first. Save a
different change in the second without reloading. The second is refused, the stored setup
contains only the first change, and the second screen names who changed it and when.

**Acceptance Scenarios**:

1. **Given** a setup at version 7, **When** Bert saves a change made on version 7, **Then** it
   is applied and the setup is at version 8, showing "last changed by Bert" and the time.
2. **Given** the setup is now at version 8, **When** Anna saves a change she made on version 7,
   **Then** it is refused as made on an old version, nothing changes, and her screen says that
   Bert changed the setup at that time, keeps her typed values visible and offers "Discard and
   reload".
3. **Given** a request that changes a setup or a material and names no version, **When** it is
   sent, **Then** it is refused, saying that the version is required, and nothing changes.
4. **Given** Anna uploaded a geometry and its processing is still running, **When** the
   processing writes the parts into the setup, **Then** the version rises, so a change Bert
   made on the setup before the parts arrived is refused.
5. **Given** a material at version 3, **When** two changes made on version 3 arrive, **Then**
   the first is applied and the second is refused in the same way.

---

### User Story 2 - A designer creates a group and manages its members (Priority: P1)

Anna creates the group "O-ring team" and adds Bert by picking his display name from the list of
accounts. She makes Bert a manager too, so he can add colleagues while she is away. Clara can
see that the group exists and who is in it, but she cannot change it. Bert later leaves another
group he no longer works in.

**Why this priority**: Sharing needs groups. Groups are managed by the designers themselves,
because asking the administrator for every change would defeat the purpose.

**Independent Test**: As Anna, create a group, add Bert, make him a manager, rename the group.
As Clara, see the group and its members and be refused when trying to change it. As Bert, add
Clara. As Anna, try to leave while being the only manager left after Bert was unmade a manager,
and be refused.

**Acceptance Scenarios**:

1. **Given** Anna is signed in, **When** she creates the group "O-ring team", **Then** the group
   exists with Anna as its only member and manager.
2. **Given** Anna manages "O-ring team", **When** she adds Bert, **Then** Bert is a member, and
   the group appears under "My groups" when Bert opens the groups screen. Bert is not asked to
   accept.
3. **Given** a group, **When** Clara (not a manager) tries to add or remove a member, change a
   manager, rename or delete it, **Then** each request is refused as "forbidden" and the group is
   unchanged.
4. **Given** a group named "O-ring team", **When** anyone creates or renames a group to
   "o-ring team " (other case, extra space), **Then** it is refused, saying that a group with that
   name already exists.
5. **Given** Anna is the only manager of a group, **When** she tries to leave it or to give up
   being a manager, **Then** it is refused, saying that she must name another manager or delete
   the group.
6. **Given** a group with items shared with it, **When** a manager deletes it, **Then** the
   screen first says how many setups and materials will no longer be shared, and after
   confirmation the group and its sharings are gone while the items stay with their owners.
7. **Given** any signed-in user, **When** they open the groups screen, **Then** they see their
   own groups first and then all other groups, each with its number of members, and on a group's
   page its members by display name, with managers and deactivated accounts marked.

---

### User Story 3 - A team edits a shared setup together (Priority: P1)

Anna shares her O-ring setup with "O-ring team". Bert now sees it in his setup list without
turning on "Show everyone's", marked as Anna's and shared with "O-ring team". He opens it and
changes the mesh size and a contact, as if it were his own. He cannot delete it or change who
it is shared with. Clara still sees it read-only and gets exactly the same refusal as before
this feature.

**Why this priority**: This is the purpose of the issue. Without it, designers on one component
transfer ownership back and forth or keep diverging duplicates.

**Independent Test**: As Anna, share a setup with a group that contains Bert. As Bert, change
every kind of input in it and see each change stored. As Bert, try to delete and to share it
and be refused with the member's message. As Clara and as Dora, try the same changes and be
refused with today's message. Take the sharing back and see Bert's next change refused.

**Acceptance Scenarios**:

1. **Given** Anna owns a setup and is a member of "O-ring team", **When** she shares it with
   that group, **Then** every member of the group may change it, and the setup shows "shared
   with: O-ring team".
2. **Given** the setup is shared with "O-ring team", **When** Bert opens his setup list with
   "Show everyone's" off, **Then** he sees it with Anna as owner and the group's name, and he
   is offered open, rename and duplicate, but not delete or share.
3. **Given** the setup is shared with "O-ring team", **When** Bert changes any input of it
   (name, geometry, parts, mesh sizes, material assignments, fixations, movements, forces,
   contacts), **Then** each change is applied like the owner's, and the setup shows "last changed
   by Bert".
4. **Given** the setup is shared with "O-ring team", **When** Bert tries to delete it or change
   its sharing, **Then** it is refused as "forbidden" with a message that only the owner can do
   that, and nothing changes.
5. **Given** the setup is shared with "O-ring team", **When** Clara (in no group it is shared
   with) or Dora (in another group) tries any change, **Then** the refusal is exactly the one of
   REQ-OW-021 today, and nothing changes.
6. **Given** Anna is a member of "O-ring team" but not of "Materials team", **When** she shares
   her setup, **Then** she can choose "O-ring team" but not "Materials team".
7. **Given** Bert has the shared setup open, **When** Anna takes the sharing back, or a manager
   removes Bert from the group, **Then** Bert's next change gets the outsider's refusal, the
   screen shows it at the action and shows the setup read-only.
8. **Given** a shared setup, **When** Bert duplicates it, **Then** the duplicate belongs to Bert
   and is shared with nobody.
9. **Given** Bert is a member of "O-ring team", **When** he opens that group's page and chooses
   "Share with this group", **Then** he sees only the setups and materials he owns that are not
   yet shared with it, can search them by name and choose several, and after confirming they are
   shared with the group.

---

### User Story 4 - A team edits a shared material together (Priority: P2)

Anna's material "NBR 70" is used by the whole team. She shares it with "O-ring team" so Bert can
correct its values after a new lab measurement. Setups that use it show, as today, that the
library values changed (REQ-SI-039).

**Why this priority**: Materials follow the same rule as setups, but fewer people edit them, so
they come after setups.

**Independent Test**: As Anna, share a material with a group containing Bert. As Bert, change
its values and name. As Bert, try to delete it and be refused. As Clara, try to change it and
get today's refusal.

**Acceptance Scenarios**:

1. **Given** a material owned by Anna and shared with "O-ring team", **When** Bert changes its
   values or its name, **Then** the change is applied and the library shows it with Anna as
   owner, "shared with: O-ring team" and "last changed by Bert".
2. **Given** the same material, **When** Bert tries to delete it or change its sharing, **Then**
   it is refused with the member's message.
3. **Given** the same material, **When** Clara tries to change or delete it, **Then** the refusal
   is exactly the one of REQ-OW-020 today.
4. **Given** a predefined material or a material without an owner, **When** anyone tries to share
   it, **Then** it is refused, and the screens offer no "Share" action for it.
5. **Given** Bert opens the material library with "Show everyone's" off, **Then** he sees his own
   materials, the materials shared with his groups, the materials without an owner and the
   predefined materials.

---

### User Story 5 - The rule holds for every client and every future endpoint (Priority: P1)

As in spec 006, the rule is enforced by the platform, not by hiding buttons. A script acting for
Clara is refused in the same way as the screens. When a developer later adds a way to change a
setup, a material or a group and forgets the check, CI fails.

**Why this priority**: One forgotten check would give every signed-in user write access.

**Independent Test**: Run the automated check of every operation that changes a setup, a
material or a group, called as the owner, as a member, as an outsider and as a member of a group
the item is not shared with. Add an unchecked test operation and see CI fail.

**Acceptance Scenarios**:

1. **Given** every operation that changes or deletes a setup or a material, **When** each is
   called by the owner, by a member, by an outsider and by a member of another group, **Then**
   each answer is the one declared for that caller, and a refused call leaves the item unchanged.
2. **Given** every operation that changes a group, **When** each is called by a manager, a
   plain member and a non-member, **Then** each answer is the one declared for that caller.
3. **Given** a new operation that changes a setup, a material or a group and has no declared
   answers, **When** CI runs, **Then** CI fails and names the operation.

---

### User Story 6 - The administrator repairs a group (Priority: P3)

The only manager of "O-ring team" leaves the company and her account is deactivated. Nobody can
add members any more. The administrator runs a command on the server that makes Bert a manager.
For an item whose owner is deactivated, the administrator can also share it with a group or take
a sharing back.

**Why this priority**: It is needed rarely. Without it, a group whose managers are all
deactivated can never change again.

**Independent Test**: Deactivate the only manager of a group. Run the command to make another
member manager and see that member manage the group. List groups. Share an item of a deactivated
owner with a group, take it back again, and delete a group, each with the command.

**Acceptance Scenarios**:

1. **Given** a group whose only manager is deactivated, **When** the administrator makes Bert a
   manager with the command, **Then** Bert can manage the group, and the command reports it.
2. **Given** an account that is not a member of the group or is deactivated, **When** the
   administrator tries to make it a manager, **Then** nothing changes and the command states the
   reason.
3. **Given** an item whose owner is deactivated, **When** the administrator shares it with a
   group or takes a sharing back with the command, **Then** the sharing changes and the command
   reports it.
4. **Given** a group, **When** the administrator deletes it with the command, **Then** the group
   and its sharings are gone and the command reports how many setups and materials lost the
   sharing.

---

### Edge Cases

- **Bert loses access in the middle of a change**: access is checked when the change is applied
  (REQ-GR-034). A change that is applied after the sharing is taken back is refused as for an
  outsider. Processing that Bert started earlier, such as a geometry import, finishes normally,
  as in spec 006.
- **Anna leaves "O-ring team" after sharing a setup with it**: the sharing stays. Her share
  dialog shows the group checked; she can uncheck it but not check it again.
- **Anna's account is deactivated**: her shared items stay editable by the members of the groups
  they are shared with. Nobody can delete them or change their sharing, except group managers
  taking a sharing away from their own group, until the administrator transfers them or changes
  the sharing with the command.
- **A group is deleted while Bert edits one of its items**: as when the sharing is taken back.
- **An item is shared with two groups and Bert is in both**: he may change it once; removing him
  from one group leaves his access through the other.
- **The owner is also a member of the group**: the owner's rights do not change.
- **The administrator transfers a shared item to a new owner** (spec 006): the sharings stay.
  The new owner may take them back.
- **A member renames a shared material to a name that is already used**: refused as today
  (REQ-SI-035, REQ-OW-037).
- **A member takes over new library values on a part of a shared setup** (REQ-SI-049): allowed,
  because it is a change to the shared setup.
- **A member assigns a material to a part of a shared setup**: allowed for any material in the
  library, as for the owner (REQ-OW-012).
- **A deactivated account is a member**: it stays in the group, marked "deactivated", and is not
  offered when adding members. Managers can remove it.
- **Two accounts have the same display name**: both appear in the add-member list with that
  name. This is accepted, as in spec 006.
- **A manager removes themself**: allowed like leaving, and refused if they are the last manager.
- **A change based on an old version would not touch what changed in between**: still refused.
  The setup is the unit; the user reloads and repeats the change.
- **The same user has the setup open in two tabs**: the second tab's change is refused in the
  same way; the screen says that they changed the setup in another tab or window (REQ-GR-075).
- **The user leaves two fields in quick succession**: the second save waits for the answer to the
  first and uses its version, so neither is refused (REQ-GR-083).
- **A mesh generation finishes while a member edits a contact**: the version is unchanged, so the
  member's change is applied (REQ-GR-050). The mesh is then shown as out of date, as spec 009
  defines.
- **Sharing and a change arrive at the same time**: they are applied one after the other
  (REQ-OW-024). Sharing does not change the item's version, so it never makes a member's change
  stale.
- **A user who owns nothing chooses "Share with this group"**: the dialog says that they own no
  setups or materials yet.
- **An owner who is in no group opens the share dialog**: it says so and links to creating a
  group.

## Requirements *(mandatory)*

Requirements use EARS notation. REQ-IDs have the form `REQ-GR-NNN` (GR = Groups) and MUST be
referenced by commits, tests and pull requests (Principle I). "Item" means a user-created
material or a setup, as in spec 006. "Changing an item" has the meaning of spec 006 and includes
renaming it. A **member of an item** is an account that is a member of at least one group the
item is shared with. An **outsider** is a signed-in account that is neither the owner nor a
member of the item.

### Functional Requirements

**Groups**

- **REQ-GR-001**: The system shall let every signed-in user create a group with a name. When a
  user creates a group, the system shall make that user its only member and a manager of it.
- **REQ-GR-002**: The system shall accept a group name of 1 to 80 characters after removing
  leading and trailing spaces. If the name is empty or longer after trimming, then the system
  shall refuse it as invalid input.
- **REQ-GR-003**: If a group is created or renamed with a name that another group already has,
  ignoring letter case, then the system shall refuse it, saying that a group with that name
  already exists.
- **REQ-GR-004**: The system shall let a manager of a group add any active account to it, rename
  it, remove any member from it, make a member a manager and stop a member being a manager.
- **REQ-GR-005**: The system shall add a member directly, without the added account accepting it.
- **REQ-GR-006**: The system shall let every member of a group leave it.
- **REQ-GR-007**: If a change would leave a group without a manager (the last manager leaving,
  being removed or giving up being a manager), then the system shall refuse it, saying that
  another manager must be named first or the group deleted.
- **REQ-GR-008**: The system shall let a manager delete a group. When a group is deleted, the
  system shall remove every sharing with that group and leave the items and their owners
  unchanged.
- **REQ-GR-009**: If a signed-in user who is not a manager of a group tries to add or remove a
  member other than themself, change a manager, rename or delete the group, then the system
  shall refuse it as "forbidden" in the standard error format (REQ-BF-005) and leave the group
  unchanged.
- **REQ-GR-010**: The system shall let every signed-in user list all groups and see each
  group's name, members by display name, which members are managers, which members are
  deactivated, and which setups and materials are shared with it.
- **REQ-GR-011**: The system shall let every signed-in user list the active accounts by display
  name, to choose members. It shall identify accounts by their opaque account identifier and
  shall never return a sign-in name (REQ-OW-050 as amended).
- **REQ-GR-012**: An account may be a member of any number of groups. A deactivated account
  stays a member of its groups until a manager removes it.

**Sharing**

- **REQ-GR-020**: The system shall let the owner of an item share it with any group the owner is
  a member of. An item may be shared with any number of groups.
- **REQ-GR-021**: If anyone other than the owner tries to share an item with a group, or the
  owner tries to share it with a group they are not a member of, then the system shall refuse
  it and change nothing.
- **REQ-GR-022**: The system shall let the owner of an item take back its sharing with any group,
  including a group the owner has since left, and shall let a manager of a group take back the
  sharing of any item with that group.
- **REQ-GR-023**: If someone tries to share a predefined material or an item without an owner,
  then the system shall refuse it and change nothing.
- **REQ-GR-024**: When a user copies a material or duplicates a setup, the system shall share
  the copy with no group, whatever the original is shared with (REQ-OW-003 unchanged).
- **REQ-GR-025**: When ownership of an item is transferred (REQ-OW-040), the system shall keep
  its sharings.
- **REQ-GR-026**: Sharing an item or taking a sharing back shall not change the item's version
  (REQ-GR-050) and shall not require one. The system shall apply it one after the other with
  changes to the same item (REQ-OW-024).

**What members may do**

- **REQ-GR-030**: The system shall let a member of an item change it in every way its owner can,
  including renaming it. For a setup this includes starting the processing of a new geometry and
  taking over new library values on its parts.
- **REQ-GR-031**: If a member of an item who is not its owner tries to delete it, then the system
  shall refuse it as "forbidden" with a message saying that only the owner can delete it, and
  shall leave the item unchanged.
- **REQ-GR-032**: If a member of an item who is not its owner tries to share it, or to take back a
  sharing with a group they do not manage, then the system shall refuse it as "forbidden" with a
  message saying that only the owner can change its sharing.
- **REQ-GR-033**: If an outsider tries to change or delete an item, then the system shall refuse
  it with exactly the status, title and message of REQ-OW-020 (material) or REQ-OW-021 (setup) as
  they are before this feature. No refusal shall name a group.
- **REQ-GR-034**: The system shall decide whether the sender is the owner or a member of an item
  when the change is applied, as in REQ-OW-024. Changes, sharings, membership changes and
  ownership transfers that arrive at the same time shall be applied one after the other.
- **REQ-GR-035**: While the owner of a shared item is deactivated, the system shall keep
  accepting changes to it from its members, and shall refuse its deletion and any new sharing by
  every user until it is transferred. Managers may still take back a sharing with their group
  (REQ-GR-022). This amends REQ-OW-044.
- **REQ-GR-036**: While an item has no owner, the system shall refuse every change to it, as in
  REQ-OW-022; it cannot have members (REQ-GR-023).

**Version of an item**

- **REQ-GR-050**: The system shall keep a version for every setup and every material, and shall
  return it with the item. The version of a setup covers its inputs: its name, geometry and parts,
  mesh sizes, material assignments, fixations, movements, forces and contacts, and any input added
  to setups by later features. It does not cover the setup's mesh (spec 009) or its runs
  (spec 010).
- **REQ-GR-051**: When an input of a setup or a material changes, whether by a user's request or by
  processing that runs later (for example the import of a geometry, which writes parts), the system
  shall raise the item's version and record which account made the change, when, and whether it
  was made by a request or by processing. Processing that runs later is recorded for the account
  whose request started it. A finished mesh generation or run does not raise the version. A
  version is never used again: undoing a change raises it as well.
- **REQ-GR-052**: Every request that changes an input of a setup or a material, or deletes it, shall
  name the version of the item it was made on. If the request names no version, then the system shall
  refuse it as "precondition required", saying that the version is required, and change nothing.
- **REQ-GR-053**: If a request names a version that is not the item's current version, then the
  system shall refuse it as "precondition failed" in the standard error format, change nothing,
  and state the current version, the display name of the account that made the last change, its
  time, whether that account is the sender, and whether the change was made by a request or by
  processing (REQ-GR-051).
- **REQ-GR-054**: The version check applies to every setup and material, shared or not. Creating
  a material or setup, copying a material, duplicating a setup and sharing do not name a version.
  Neither do the operations on a setup's mesh (start, delete, dismiss a failed generation; spec
  009) and on its runs (start, cancel, delete, change settings of an incomplete run; spec 010).
- **REQ-GR-055**: The system shall check the version when the change is applied, after the
  checks of REQ-GR-034, so that an outsider always gets the refusal of REQ-GR-033, whatever
  version it names.

**Lists and the API**

- **REQ-GR-060**: When the system returns an item to a signed-in user, it shall state whether
  that user owns it, may change it, may delete it and may share it, and shall list the groups it
  is shared with by identifier and name. This extends REQ-OW-014.
- **REQ-GR-061**: When the system returns an item, it shall include the display name of the
  account that changed it last, the time of that change, and whether that account is the user who
  reads it. Display names are not unique, so clients shall not tell the last from the name.

**Screens**

- **REQ-GR-070**: When a user opens the material library, the setup list or the material choice
  for a part with "Show everyone's" off, the screen shall show the items the user owns, the items
  shared with any group the user is a member of, the items without an owner and the predefined
  materials. It shall tell the user's own items by the "owns" statement of REQ-GR-060. This
  amends REQ-OW-035 and the spec 006 clarification of 2026-12-05.
- **REQ-GR-071**: The setup list and the material library shall show, for every shared item, its
  owner and the names of the groups it is shared with.
- **REQ-GR-072**: The screens shall offer rename and the input screens for every item the user
  may change, delete only for items the user may delete, and "Share" only for items the user may
  share (REQ-GR-060). This amends REQ-OW-031, REQ-OW-032 and REQ-OW-033.
- **REQ-GR-073**: The setup list, the setup screen and the material library shall offer a "Share"
  action for an item the user may share. It shall open a dialog with one choice per group the
  user is a member of, and the groups the item is shared with but the user has left, which can
  only be removed. While the user is a member of no group, the dialog shall say so and link to
  creating a group.
- **REQ-GR-074**: The setup screen and the material library shall show "last changed by <display
  name>" and the time of that change for every item.
- **REQ-GR-075**: If a change is refused under REQ-GR-053, then the screen shall say what changed
  the item and when, keep the values the user typed visible, and offer an action whose label says
  that the typed values are discarded and the item reloaded. The screen shall not save the typed
  values on its own. It names the other account by display name; when the last change was made by
  processing the same user started, it says that the processing finished (for example "The
  geometry you uploaded has been imported."); when it was the same user by a request, it says that
  they changed the item in another tab or window.
- **REQ-GR-083**: The screens shall send the changes of one item one after the other, each with the
  version from the answer to the previous change, so that two quick changes by the same user (for
  example leaving two fields in a row) are never refused under REQ-GR-053. A change that waits
  keeps the version the user saw when they made it; only the answers to the user's own changes on
  the same screen move it on. If the answer to a change does not say whether it was made (no
  answer, or a server error), then the screen shall read the item before it sends the next change:
  it goes on if at most that change of the user's own was made, and otherwise shows the refusal
  of REQ-GR-075. If the user gives up such a change in a list, then the list shall be read again.
- **REQ-GR-076**: If a member's change is refused because they are no longer a member, then the
  screen shall show the refusal at the place of the action and show the item read-only, as in
  REQ-OW-034.
- **REQ-GR-077**: The main navigation shall offer a "Groups" screen. It shall list the groups the
  user is a member of first, then all other groups, each with its number of members, and offer to
  create a group.
- **REQ-GR-078**: A group's page shall show its name, its members by display name with managers
  and deactivated accounts marked, and the setups and materials shared with it. It shall offer
  "Leave group" to every member, and add member, remove member, make or stop being manager,
  rename and delete to managers. Managers shall be offered to take back the sharing of each item
  listed there.
- **REQ-GR-079**: When a manager chooses to delete a group, the screen shall say how many setups
  and materials will no longer be shared and delete the group only after the manager confirms.
- **REQ-GR-080**: A group's page shall offer its members "Share with this group". The dialog shall
  list, separately for setups and materials, only the items the user owns that are not yet shared
  with that group, let the user search them by name and choose several, and share the chosen ones
  when the user confirms. While the user owns no setup or material, it shall say so.
- **REQ-GR-081**: The add-member choice shall list only active accounts that are not yet members,
  by display name.
- **REQ-GR-082**: The screens of this feature shall follow the accessibility and theme behaviour
  of spec 002 and the design language of spec 007.

**Simulation runs** (rule for issue #45)

- **REQ-GR-090**: Where simulation runs exist (spec 010), the system shall let every signed-in
  user see the runs of every setup, shall let the owner and the members of a setup start runs of
  it, cancel and delete any of its runs and change the settings of an incomplete run. This
  replaces the run rule in the assumptions of spec 006 and matches REQ-RN-050 of spec 010.
- **REQ-GR-091**: Where mesh generation exists (spec 009), the system shall let the owner and the
  members of a setup start a mesh generation, delete the mesh and dismiss a failed generation.
  This amends REQ-ME-060 of spec 009.

**Administration**

- **REQ-GR-100**: The system shall provide an administrator command on the server, like the
  commands of spec 004 and REQ-OW-040, that lists groups with their managers and members, makes a
  member of a group its manager, deletes a group, and shares an item with a group or takes the
  sharing back. The command may share any item that has an owner and is not predefined, with any
  group, whether or not the owner is active or a member of that group, and may take back any
  sharing.
- **REQ-GR-101**: If the command names a group, account or item that does not exist, an account
  that is deactivated or not a member when it must be one, or an item that cannot be shared
  (REQ-GR-023), then it shall change nothing and state the reason.
- **REQ-GR-102**: When the command deletes a group, it shall report how many setups and
  materials lost the sharing.

**Privacy and logs**

- **REQ-GR-110**: The system shall not reveal any account's sign-in name to other users. It may
  return opaque account identifiers. This amends REQ-OW-050.
- **REQ-GR-111**: When a group is created, renamed or deleted, a member is added or removed or
  leaves, a manager is named or stops being one, or an item is shared or its sharing taken back,
  the system shall write one structured log event naming the acting account and the identifiers
  of the group, the affected account or the item, and no names.
- **REQ-GR-112**: When the system refuses a change under REQ-GR-031, REQ-GR-032 or REQ-GR-033, the
  log event of REQ-OW-051 shall also state whether the acting account was a member of the item.
- **REQ-GR-113**: When the system refuses a change under REQ-GR-053, it shall write one
  informational log event with the acting account, the kind and identifier of the item and both
  versions.
- **REQ-GR-114**: Every run of the command of REQ-GR-100 shall write one structured log event, as
  in REQ-OW-052.

**Quality gates**

- **REQ-GR-120**: When CI runs, an automated check shall call every operation that changes or
  deletes a setup or a material (as defined in REQ-OW-061) as the owner, as a member, as an
  outsider and as a member of a group the item is not shared with. Each operation declares the
  expected answer for each of the four. The check shall fail unless every answer is the declared
  one and every refused call leaves the item unchanged. This replaces REQ-OW-060.
- **REQ-GR-121**: When CI runs, an automated check shall call every operation that changes a
  group as a manager, as a plain member and as a signed-in user who is not a member, and shall
  fail unless every answer is the declared one.
- **REQ-GR-122**: When CI runs and an operation that changes a setup, a material or a group has
  no declared answers and is not on the fixed list of REQ-OW-061, CI shall fail and name the
  operation. Sharing and taking back a sharing change an item and need declared answers.
  Creating a group is open to every signed-in user and joins the fixed list of REQ-OW-061
  (`createGroup`), because the group it creates has no managers or members yet.
- **REQ-GR-123**: When CI runs, an automated check shall send every operation of REQ-GR-052 once
  without a version and once with an old version, and shall fail unless each is refused as
  required and the item is unchanged. The operations named in REQ-GR-054 are marked as needing no
  version, and the check fails for a write operation that is in neither group. A screen test
  shall save two fields of one step in quick succession and fail if either is refused
  (REQ-GR-083).
- **REQ-GR-124**: When CI runs, the tests for this feature shall run with the existing gates:
  lint, type checks, boundary checks, and coverage at or above 70% for backend and frontend.

### Key Entities

- **Group**: A named set of accounts. Has a unique name (ignoring case), members and at least
  one manager. Created by any signed-in user. Readable by every signed-in user.
- **Membership**: An account's place in a group, as a plain member or a manager. An account may
  have any number of memberships. Deactivated accounts keep theirs.
- **Sharing**: The fact that an item is shared with a group. Made only by the item's owner;
  removed by the owner, by a manager of that group, when the group is deleted, or by the
  administrator. Copies do not inherit it; transfers keep it.
- **Item version**: A number per setup and per material that rises with every stored change,
  with the account that made the last change and its time.
- **Material** and **Setup** (specs 003, 006): gain sharings and a version with "last changed
  by". Their owner (spec 006) is unchanged.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In the acceptance tests, 0 changes are lost: every change made on an old version is
  refused and the stored item equals the result of the accepted changes only.
- **SC-002**: 100% of the operations that change or delete a setup, a material or a group give
  the declared answer to each of the callers of REQ-GR-120 and REQ-GR-121, verified in CI against
  the full API description.
- **SC-003**: For an outsider, 100% of refusals of changes to a shared item are identical in
  status, title and message to the refusals before this feature.
- **SC-004**: A designer creates a group, adds two colleagues and shares a setup with it in
  under 2 minutes, without help.
- **SC-005**: A member who gets a refusal for an old version is back in an editable, current
  setup in under 15 seconds, and is told who made the other change.
- **SC-006**: A search of all responses produced by the test run finds 0 occurrences of another
  user's sign-in name.
- **SC-007**: Every group change, sharing change and refusal in the test run produces exactly one
  log event, and the log contains 0 display names, sign-in names, passwords or session secrets.
- **SC-008**: Test coverage for backend and frontend stays at or above 70%.

## Assumptions

- **Delivered in three pull requests** (the plan may refine this): PR 1 is the version check of
  User Story 1, delivered before groups exist; PR 2 covers groups, sharing of setups, the run rule
  and the CI checks; PR 3 covers sharing of materials and the material library screens.
- **Specs 003 and 006 are updated in the pull request that changes the rule they state**:
  - spec 003: REQ-SI-096 and every requirement that changes a setup or material (the version is
    required) — PR 1;
  - spec 006: the assumption "One kind of user" (groups exist; still no roles in the app), the
    clarification of 2026-12-05, REQ-OW-014, REQ-OW-031 to REQ-OW-033, REQ-OW-035, REQ-OW-044,
    REQ-OW-050, REQ-OW-060, REQ-OW-061 (`createGroup` joins the fixed list, and `/api/v1/groups`
    is covered) and the assumption on runs — PR 2 and PR 3;
  - spec 009 (mesh generation): REQ-ME-060 (REQ-GR-091) — PR 2. Spec 010 (simulation runs)
    needs no amendment: REQ-RN-050 already lets everyone who may change the setup act on runs.
- **No administrator role in the app.** The administrator still acts only through commands on the
  server. An in-app administrator role is a separate issue (#131). *Amended by spec 013: an
  administrator can repair groups in the app (REQ-AD-040 to REQ-AD-045) and sees sign-in names
  (REQ-AD-070, an exception to REQ-GR-110).*
- **No history of changes.** The platform records only who changed an item last and when. A
  history is a separate issue (#132). *Amended by spec 014: every setup and user material has a
  history of changes (REQ-CH-001), and the refusal of REQ-GR-053 offers the changes made in
  between (REQ-CH-045, REQ-CH-074).*
- **No notifications** exist in the platform; being added to a group or receiving a sharing shows
  only in the lists.
- **No merging** of conflicting changes. The setup is the unit of the version; a refused user
  reloads and repeats the change.
- **Known limit: a lost answer and a second tab.** If a change never reaches the server and the
  same user makes exactly one other change in another tab before trying again, the screen cannot
  tell that change from the lost one and overwrites it (REQ-GR-083). This needs a lost request and
  two tabs of one user at the same time, and never concerns a change by someone else.
- **The standard way of naming a version in a request** (as in HTTP conditional requests) is used;
  the plan decides the details. "Precondition required" and "precondition failed" are the standard
  answers.
- **Groups are not secret.** The designers form one team at the project partner; group names and
  members are readable by everyone, like items (spec 006).
- **Account identifiers are opaque** and not secret. The privacy concern of REQ-OW-050 is the
  sign-in name, which may be an e-mail address.
- **Only active accounts** can be added to a group or named manager (spec 004 accounts are never
  deleted).
- **Users still cannot hand over ownership.** Transfer stays with the administrator (REQ-OW-040).
- **Specs 009 (mesh generation) and 010 (simulation runs)** are written at the same time as this
  one. Whichever of them merges after this spec adopts REQ-GR-054, REQ-GR-090 and REQ-GR-091: its
  operations are marked as needing no version and get rows for the four callers. If this spec
  merges after them, it amends REQ-ME-060 in the same pull request.
- **Managers decide who may edit shared items.** A manager adds any active account to a group
  without asking the owners of the items shared with it (REQ-GR-005), so the people who may change
  an item can grow without the owner. This fits one team that trusts each other; the owner can see
  every group's members and take a sharing back at any time.
- **Dependencies**: ownership and its checks (spec 006), sign-in, accounts and display names
  (spec 004), setups and the material library (spec 003), the error format and job queue
  (spec 001), screens, theme and design language (specs 002 and 007).
