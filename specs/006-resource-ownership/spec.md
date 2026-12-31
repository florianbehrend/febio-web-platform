# Feature Specification: Resource Ownership

**Feature Branch**: `006-resource-ownership`

**Created**: 2026-12-04

**Status**: Approved (spec 2026-12-06, pull request 52; plan 2026-12-08)

**Input**: User description: "Ownership over resources. Now that sign-in exists (spec 004), decide and implement who may see, change and delete user-created materials (issue #27, REQ-SI-036) and setups (issue #41). Both follow the same rule. Everything must remain secure."

## Clarifications

### Session 2026-12-04

- Q: Who may see and who may change another person's material or setup? → A: Everyone can read, only the owner can write. Every signed-in user sees every material and every setup and may copy or duplicate it, or assign a material to a setup of their own. Only the owner may change or delete it. Other users are refused, and the screens offer them only Copy or Duplicate.
- Q: Does the rule cover materials only (#27), or setups as well (#41)? → A: Both. One rule for materials and setups, in one feature.
- Q: How do materials and setups without an owner behave (items created before this feature, and items that should get a new owner)? → A: Every signed-in user may read and copy them. Nobody may change them. The administrator gives them an owner with a command on the server.
- Q: Do material names stay unique across the whole library once materials have owners? → A: Yes. REQ-SI-035 is unchanged.
- Q: When a designer opens the material library or the setup list, should they see everyone's items by default, or only their own? → A: Only their own by default. Predefined materials always count as their own. A "Show everyone's" switch shows all items.
- Q: Should the administrator's transfer command also be able to move one specific material or setup, not only all items of an account or all items with no owner? → A: Yes. The command moves either one named item, all items of an account, or all items with no owner.

### Session 2026-12-05

- Q: Right after the migration nothing has an owner, so the "own items" default would show every user an empty setup list until the administrator runs the transfer. How is that avoided? → A: The default view also shows items without an owner. Like predefined materials, they are shared and read-only, so nothing disappears after the deploy and no deploy step can be forgotten. This refines the previous session's answer on the list default.
- Q: The screens never see account IDs (REQ-OW-050). How do they tell which items are the user's own? → A: From the flag of REQ-OW-014 ("may change"): an item the user may change is their own. The screens filter the full list themselves; the API gets no new filter parameter. *Amended by spec 011 (REQ-GR-060, REQ-GR-070): "may change" is also true for a member of a group a setup is shared with, so own setups are told by the statement "owns", and the default view also shows the shared ones.*

### Session 2026-12-13 (issue 79, walk-through T065)

- Q: A user saves a material under a name that a colleague's material already uses. With "Show everyone's" off they cannot see that material, so the refusal looks wrong. What does the screen say? → A: It says that the name is used by a material of that colleague (display name) and points to "Show everyone's" (REQ-OW-037). The API's message is unchanged: the switch is a term of the screens, and the API also serves other clients.

### Session 2026-12-14 (issue 82, review of pull request 81)

- Q: With "Show everyone's" on, a name taken by a colleague's material got the usual message, so the user did not know which of the listed materials it is or whose. What does the screen say? → A: It names the owner in both cases. The hint about the switch appears only while the material is not shown (REQ-OW-037).

### Session 2026-12-16 (issue 83, idea from the review of pull request 81)

- Q: After the message of REQ-OW-037 the user has to close the dialog, turn on "Show everyone's" and look for the material. Can the screen take them there, and what does "open" mean when there is no material detail page? → A: The message comes with an action that closes the dialog, turns the switch on if it is off, and moves to the row of that material in the list, which is marked (REQ-OW-038). The address of the page does not change.
- Q: What happens to the values typed into the dialog? → A: They are discarded, as with "Cancel", and the action says so in its label ("Discard and show it"). Keeping a draft is not part of this.

## User Scenarios & Testing *(mandatory)*

The users of this feature are the product designers at the project partner ("user" below). They work
as a team and reuse each other's work. The administrator from spec 004 is the team member who
runs the platform. Clients other than the screens are users too: scripts, and later agents
that act for a signed-in user.

### User Story 1 - Only the owner changes a material (Priority: P1)

Anna creates the material "NBR 70" and uses it in her setups. Her colleague Bert sees it in the
library. He can use it in his own setup or copy it to make a variant. He cannot change or
delete Anna's material, so her setups and her planned simulations do not change without her
knowing.

**Why this priority**: REQ-SI-036 already promises that users edit only the materials they
created, but today anyone can change or delete any material. This story alone closes issue #27.

**Independent Test**: Sign in as Anna and create a material. Sign in as Bert and check four
things: he sees the material and its owner; he can copy it and assign it to his own setup;
his attempts to edit or delete it are refused, through the screens and directly through the
API; the material is unchanged afterwards.

**Acceptance Scenarios**:

1. **Given** Anna is signed in, **When** she creates a material, **Then** the library shows
   it with Anna as owner, and she can edit and delete it.
2. **Given** a material owned by Anna, **When** Bert opens the material library, **Then** he
   sees the predefined materials, the materials without an owner and his own materials, but
   not Anna's. **When** he turns on "Show everyone's", **Then** he sees Anna's material with
   its values and Anna as owner, and the only action offered for it is "copy".
3. **Given** a material owned by Anna, **When** Bert copies it, **Then** the copy belongs to
   Bert and he can edit and delete it.
4. **Given** a material owned by Anna, **When** Bert assigns it to a part of a setup he owns,
   **Then** the assignment is stored as for any other material (REQ-SI-048).
5. **Given** a material owned by Anna, **When** Bert tries to edit or delete it through the
   API, **Then** the request is refused with a message saying that only the owner can change
   it and suggesting a copy, and the material is unchanged.
6. **Given** a predefined material, **When** any user tries to edit or delete it, **Then** it
   is refused as before (REQ-SI-037).

---

### User Story 2 - Only the owner changes a setup (Priority: P1)

Anna prepares the O-ring setup for a demo. Bert can open it, look at every input and at the 3D
preview, and duplicate it to try a different friction value. He cannot rename it, delete it,
upload a new geometry or change any of its inputs.

**Why this priority**: A setup is the unit that later becomes a simulation run (issues #45,
#46). Its ownership must be settled before runs and results are attached to it. This story
closes issue #41.

**Independent Test**: Sign in as Anna and create a setup with a geometry, a material
assignment, a fixation and a contact. Sign in as Bert and check three things: he sees the
setup read-only; every attempt to change any part of it is refused, through the screens and
through the API; the setup is unchanged afterwards.

**Acceptance Scenarios**:

1. **Given** Anna is signed in, **When** she creates a setup, **Then** the setup list shows
   it with Anna as owner, and she can change everything in it.
2. **Given** a setup owned by Anna, **When** Bert opens the setup list, **Then** he sees his own
   setups and the setups without an owner, but not Anna's. **When** he turns on "Show
   everyone's", **Then** he sees Anna's setup with Anna as owner, and the only actions offered
   for it are "open" and "duplicate".
3. **Given** a setup owned by Anna, **When** Bert opens it, **Then** every input is shown
   read-only, the screen says that the setup belongs to Anna, and it offers to duplicate it.
4. **Given** a setup owned by Anna, **When** Bert tries any change to it through the API
   (rename, delete, upload geometry, change a part, a material assignment, a fixation, a
   movement, a force or a contact), **Then** each request is refused and the setup is
   unchanged.
5. **Given** a setup owned by Anna, **When** Bert duplicates it (REQ-SI-006), **Then** the
   duplicate belongs to Bert and he can change it.

---

### User Story 3 - The rule holds for every client and every future endpoint (Priority: P1)

The rule is enforced by the platform itself, not only by hiding buttons. A script, a
hand-written API call or a later agent acting for Bert is refused in exactly the same way.
When a developer later adds a new way to change a setup or a material and forgets the
ownership check, CI fails.

**Why this priority**: Hiding buttons is not security. Without an automatic check, one
forgotten endpoint reopens the hole for everyone. This mirrors REQ-AU-011 and REQ-AU-012 of
spec 004.

**Independent Test**: Run the automated check of every operation that changes a material or
a setup, called as a user who is not the owner. Add a test operation that has no ownership
check and see the check fail.

**Acceptance Scenarios**:

1. **Given** every operation in the API description that changes a material or a setup,
   **When** each one is called by a signed-in user who is not the owner, for an existing item
   and with a request the owner's call would accept, **Then** each is refused as "forbidden"
   and nothing changes.
2. **Given** a new operation that changes a setup and is neither checked nor listed as open
   to every signed-in user, **When** CI runs, **Then** CI fails and names the operation.
3. **Given** a request that creates or changes a material or setup and names an owner in its
   content, **When** it is sent, **Then** it is refused as invalid input, and the owner is
   always the signed-in user.

---

### User Story 4 - The administrator gives items an owner (Priority: P2)

Materials and setups created before this feature have no owner, so nobody can change them.
When a designer leaves the team and their account is deactivated, their items can no longer be
changed either. Sometimes one colleague has to take over one particular setup, for example a
demo setup while its owner is away. The administrator runs a command on the server that moves
these items, or a single item, to an active account. It works like the account commands of spec 004.

**Why this priority**: Without it, existing data and the work of former colleagues stay
read-only for ever. It is needed only now and then, so it comes after the rule itself.

**Independent Test**: On a stack with materials and setups that have no owner, run the command
to give all of them to Anna. Check that Anna can now change them and Bert still cannot. Then
deactivate Anna, move her items to Bert, and check the reported numbers. Finally, move one of
Bert's setups to Anna and check that only that setup changed owner.

**Acceptance Scenarios**:

1. **Given** materials and setups without an owner, **When** the administrator transfers "all
   items without an owner" to Anna, **Then** Anna owns them, the command reports how many
   materials and setups it moved, and predefined materials still have no owner.
2. **Given** a deactivated account that owns items, **When** the administrator transfers that
   account's items to Bert, **Then** Bert owns them and can change them.
3. **Given** a target account that does not exist or is deactivated, **When** the
   administrator runs the transfer, **Then** nothing changes and the command states the
   reason.
4. **Given** a transfer limited to setups, **When** it runs, **Then** only setups change owner.
5. **Given** a setup owned by Anna, **When** the administrator transfers that one setup to
   Bert, **Then** Bert owns it, Anna's other items are unchanged, and the command reports one
   setup moved.
6. **Given** an identifier that names no material or setup, or names a predefined material,
   **When** the administrator transfers that item, **Then** nothing changes and the command
   states the reason.

---

### Edge Cases

- **Ownership moves while a user is editing**: Bert has his own setup open. Meanwhile the
  administrator transfers it to Anna. Bert's next change is checked against the owner at that
  moment and refused. The screen shows the message at the place of the action and shows the
  setup read-only.
- **A change and a transfer arrive at the same time**: they are applied one after the other
  (as in REQ-SI-096). The change is accepted only if its sender owns the item when the change
  is applied.
- **The item does not exist**: the answer is "not found", whoever sends the request. Every item
  can be read anyway, so this reveals nothing.
- **Bert assigns Anna's material, then Anna changes or deletes it**: Bert's assignment keeps
  its own copy of the values (REQ-SI-038) and shows the note of REQ-SI-039. Bert can take over
  the new values (REQ-SI-049), because that changes his setup, not Anna's material.
- **Bert tries to take over new library values on a part of Anna's setup**: refused. It is a
  change to Anna's setup.
- **Geometry processing is running when the setup is transferred**: the processing finishes
  normally. It was started by a change that was accepted.
- **A copy would get a name that is already used**: it is named as before ("copy", "copy 2",
  …), because names stay unique across the library.
- **Two owners have the same display name**: both are shown with that name. Display names are
  chosen by the administrator and are not unique (spec 004). This is accepted.
- **A new user opens the setup list**: it shows only the setups without an owner, if there
  are any, because they own nothing yet. The screen says that they have no setups of their own
  and points to "Show everyone's" and to creating a setup (REQ-OW-036).
- **Right after the deploy of this feature**: no item has an owner yet (REQ-OW-006). The
  default view still shows every existing setup and material, read-only, so nobody sees an
  empty list before the administrator runs the transfer. Once an item is transferred, it
  appears in the default view of its new owner only.
- **Bert creates "NBR 70" while Anna's "NBR 70" is hidden**: names stay unique across the
  library (REQ-SI-035), so the name is refused. With "Show everyone's" off Bert cannot see
  Anna's material, so the screen says that the name is used by a material of Anna and points to
  the switch (REQ-OW-037). With the switch on the screen still names Anna, without the hint
  about the switch. In both cases Bert can choose "Discard and show it": the dialog closes
  without saving, the switch is on, and Anna's "NBR 70" is the marked row of the list
  (REQ-OW-038). A name used by one of his own materials, by a predefined material or by a
  material without an owner gets the usual message and no such action.
- **Bert duplicates Anna's setup while "Show everyone's" is on**: the duplicate belongs to
  Bert, so it also appears when he turns the switch off.
- **An item without an owner is shown**: it says "no owner" instead of a name. It offers only
  copy or duplicate.
- **The owner's account is deactivated**: the items stay visible with the owner's display name
  and stay read-only for everyone until the administrator transfers them.

## Requirements *(mandatory)*

Requirements use EARS notation. REQ-IDs have the form `REQ-OW-NNN` (OW = Ownership) and MUST be
referenced by commits, tests and pull requests (Principle I). "Item" below means a
user-created material or a setup. "Changing a setup" includes every input inside it: name,
geometry, parts, mesh sizes, material assignments, fixations, prescribed movements, forces and
contacts, and any input added to setups by later features.

### Functional Requirements

**Recording the owner**

- **REQ-OW-001**: When a user creates a material, the system shall record the signed-in
  user's account as the owner of that material.
- **REQ-OW-002**: When a user creates a setup, the system shall record the signed-in user's
  account as the owner of that setup.
- **REQ-OW-003**: When a user copies a material or duplicates a setup, the system shall record
  the signed-in user's account as the owner of the copy, whoever owns the original.
- **REQ-OW-004**: The system shall take the owner of an item only from the signed-in session.
  If a request to create or change an item names an owner, then the system shall refuse it as
  invalid input and shall not save anything.
- **REQ-OW-005**: The system shall keep predefined materials without an owner. They remain
  read-only for everyone (REQ-SI-037).
- **REQ-OW-006**: The system shall keep items that existed before this feature without an
  owner until the administrator transfers them (REQ-OW-040).

**Reading and reusing**

- **REQ-OW-010**: The system shall let every signed-in user list and view every material and
  every setup, whoever owns it. For a setup this includes its geometry, parts, 3D preview and
  every input.
- **REQ-OW-011**: The system shall let every signed-in user copy any material and duplicate
  any setup.
- **REQ-OW-012**: The system shall let a user assign any material in the library to a part of
  a setup that user owns, whoever owns the material.
- **REQ-OW-013**: When the system shows or returns an item, it shall include the display name
  of the item's owner. For an item without an owner it shall say "no owner", and a predefined
  material keeps its "predefined" label. *Amended by spec 013: it also states whether the
  owner's account is active (REQ-AD-036).*
- **REQ-OW-014**: When the system returns an item to a signed-in user, it shall state whether
  that user may change the item. (Amended by spec 011, REQ-GR-060, for setups: it also states
  whether the user owns, may delete and may share the setup, and "may change" includes the
  members of the groups it is shared with.)

**Changing and deleting**

- **REQ-OW-020**: If a signed-in user who is not the owner of a material tries to edit or
  delete it, then the system shall refuse the request with a "forbidden" error in the standard
  error format (REQ-BF-005), and shall leave the material unchanged. The error message says
  that only the owner can change the material and suggests making a copy.
- **REQ-OW-021**: If a signed-in user who is not the owner of a setup tries to change or delete
  it, then the system shall refuse the request with a "forbidden" error in the standard error
  format, and shall leave the setup unchanged. The error message says that only the owner can
  change the setup and suggests duplicating it.
- **REQ-OW-022**: While an item has no owner, the system shall refuse every change to it and
  its deletion, by every user, as in REQ-OW-020 and REQ-OW-021.
- **REQ-OW-023**: If a request refers to a material, setup or part of a setup that does not
  exist, then the system shall answer "not found", whoever sends it.
- **REQ-OW-024**: The system shall check ownership when the change is applied, not earlier.
  Changes and ownership transfers that arrive at the same time shall be applied one after the
  other (as in REQ-SI-096), and a change shall be applied only if its sender owns the item at
  that moment.
- **REQ-OW-025**: The system shall enforce REQ-OW-020 to REQ-OW-024 for every client of the
  API (the screens, scripts and later agents acting for a signed-in user), not only by
  hiding actions in the screens.

**Screens**

- **REQ-OW-030**: The material library shall show the owner of every user-created material
  (REQ-OW-013).
- **REQ-OW-031**: The material library shall offer edit and delete only for materials the
  signed-in user may change. For every other material it shall offer only copy.
- **REQ-OW-032**: The list of setups shall show the owner of every setup. It shall offer
  rename and delete only for setups the signed-in user may change. For every other setup it
  shall offer only open and duplicate. (Amended by spec 011, REQ-GR-071 and REQ-GR-072: delete
  and share only for setups the user may delete and share; a shared setup also names its groups.)
- **REQ-OW-033**: When a user opens a setup they may not change, the input screens shall show
  every input read-only, say who owns the setup (or that it has no owner), and offer to
  duplicate it. (By spec 011, REQ-GR-030 and REQ-GR-072, the members of a setup may change it,
  so they get the input screens.)
- **REQ-OW-034**: If the system refuses a change as forbidden, then the screen shall show the
  error message at the place of the action and show the item's current state again.
- **REQ-OW-035**: When a user opens the material library, the setup list or the material choice
  for a part, the screen shall show only the items that user owns, the items without an owner
  and the predefined materials, and shall offer a "Show everyone's" switch. While the switch is
  on, the screen shall show every item (REQ-OW-010). The screen shall tell the user's own items
  by the flag of REQ-OW-014 and items without an owner by REQ-OW-013, never by an account ID
  (REQ-OW-050); the list operations of the API keep returning every item. (Amended by spec 011,
  REQ-GR-070, for setups: the screen also shows the setups shared with a group of the user, and
  tells the user's own by the "owns" statement of REQ-GR-060.)
- **REQ-OW-036**: While the list shown under REQ-OW-035 contains no items the user owns, the
  screen shall say so and point to creating an item and to the "Show everyone's" switch.
- **REQ-OW-037**: If the system refuses to save a material because its name is already used,
  and that name belongs to a material of another user, then the screen shall say that the
  name is used by a material of that owner, named by display name. While the screen does not
  show that material (REQ-OW-035), the message shall also point to the "Show everyone's"
  switch.
- **REQ-OW-038**: While the screen shows the message of REQ-OW-037, the screen shall offer an
  action whose label says that the entered values are discarded. When the user chooses it,
  the screen shall close the dialog without saving, turn on the "Show everyone's" switch if it
  is off, move the keyboard focus to the row of the material that has the name, and mark that
  row until the user changes the switch or starts another action in the library.

**Administration**

- **REQ-OW-040**: The system shall provide an administrator command on the server, like the
  account commands of spec 004, that transfers ownership of items to an active account. It
  selects exactly one of: one material or setup named by its identifier, all items of a given
  account, or all items without an owner. The last two can be limited to materials or to
  setups. *Amended by spec 013: an administrator can also transfer in the app, there only
  items whose owner is deactivated or missing and never to their own account (REQ-AD-030,
  REQ-AD-035); a transfer by the command is written to the administration record
  (REQ-AD-065).*
- **REQ-OW-041**: When the transfer command finishes, it shall report how many materials and
  how many setups it transferred.
- **REQ-OW-042**: If the target account does not exist or is deactivated, the given source
  account does not exist, or the given item identifier names no material or setup, then the
  transfer command shall change nothing and shall state the reason.
- **REQ-OW-043**: The transfer command shall never give a predefined material an owner. If
  one is named by its identifier, then the command shall change nothing and shall state the
  reason.
- **REQ-OW-044**: While the account that owns an item is deactivated, the system shall keep
  the item visible, with the owner's display name, and shall refuse changes to it by every
  user until it is transferred. (Amended by spec 011, REQ-GR-035, for setups: members keep
  changing a shared setup while its owner is deactivated; nobody can delete or share it.)

**Privacy and logs**

- **REQ-OW-050**: The system shall not reveal an owner's sign-in name or account identifier to
  other users. It shall show only the display name. (Amended by spec 011, REQ-GR-110: opaque
  account identifiers may be returned, for example in the parameters of a job.)
- **REQ-OW-051**: When the system refuses a change because the user is not the owner, it shall
  write one structured log event. The event names the acting account, the kind of item and the
  item's identifier, and contains no names, passwords or request content.
- **REQ-OW-052**: When the transfer command runs, the system shall write one structured log
  event with the source (an account, "no owner" or the single item's identifier), the target
  account and the numbers of materials and setups transferred.
- **REQ-OW-053**: When a user changes or deletes an item, the log event for that change shall
  name the acting account.

**Quality gates**

- **REQ-OW-060**: When CI runs, an automated check shall call every operation in the API
  description that changes or deletes a material or a setup (as defined in REQ-OW-061), except
  the operations on the fixed list of REQ-OW-061, as a signed-in user who is not the owner. Each
  call shall refer to an existing item and use a request that the owner's call would accept.
  The check shall fail unless every call is refused as "forbidden" (REQ-OW-020, REQ-OW-021) and
  the item is unchanged. (Extended by spec 011, REQ-GR-120, for setups: the check calls each
  operation as the owner, a member, an outsider and a member of another group.)
- **REQ-OW-061**: When CI runs and an operation that changes or deletes a material or a setup
  is neither covered by the check of REQ-OW-060 nor on the fixed list of operations open to
  every signed-in user, CI shall fail and name the operation. An operation changes a material
  or a setup if it uses any method other than GET under `/api/v1/materials` or
  `/api/v1/setups`. The fixed list is exactly: `createMaterial`, `copyMaterial`,
  `estimateNeoHookeFromHardness`, `createSetup`, `duplicateSetup` (REQ-SI-006) and, since
  spec 011, `createGroup`; the operations under `/api/v1/groups` are covered in the same way
  (REQ-GR-121, REQ-GR-122). Creating
  anything inside an existing setup, for example a contact, is a change to that setup.
- **REQ-OW-062**: When CI runs, the tests for this feature shall run with the existing gates:
  lint, type checks, boundary checks, and coverage at or above 70% for backend and frontend.

### Key Entities

- **Owner**: The user account (spec 004) that may change and delete an item. An item has at
  most one owner. Predefined materials, and items that existed before this feature, have none
  until the administrator transfers them. Accounts are never deleted (spec 004), so an owner
  always exists, though it may be deactivated.
- **Material** (spec 003): gains an owner. Every signed-in user can read it. Only its owner can
  change it, and predefined materials cannot be changed at all.
- **Setup** (spec 003): gains an owner. Every signed-in user can read it, together with
  everything inside it. Only its owner can change it.
- **Ownership transfer**: One run of the administrator command. Has a source (one item, an
  account or "no owner"), a target account, a scope (materials, setups or both) and the
  numbers of items moved. It is recorded in the log only.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of the API operations that change or delete a material or a setup refuse a
  signed-in user who is not the owner. This is verified automatically against the full API
  description in CI.
- **SC-002**: In the acceptance tests, a refused change leaves the item unchanged in 100% of
  cases (its values and version are the same before and after).
- **SC-003**: A designer turns a colleague's material or setup into an editable variant of
  their own in under 30 seconds, without help.
- **SC-004**: A search of all responses produced by the test run finds 0 occurrences of
  another user's sign-in name or account identifier.
- **SC-005**: A team member who did not build this feature transfers all items of a deactivated
  account to another account in under 5 minutes, using only the documentation.
- **SC-006**: Every refused change in the test run produces exactly one log event, and the log
  contains 0 occurrences of test passwords, session secrets or sign-in names.
- **SC-007**: Test coverage for backend and frontend stays at or above 70%.

## Assumptions

- **Everyone can read, only the owner can write** (clarified 2026-12-04). The designers work as
  one team and reuse each other's work. Copy and duplicate give every user an editable variant,
  so nobody needs write access to a colleague's item.
- **One kind of user** (spec 004). There are no roles, teams or sharing with named people.
  Nobody but the owner can change an item, including the administrator inside the app. The
  administrator acts only through the command on the server. *Amended by spec 013: an
  administrator can also transfer ownership in the app (REQ-AD-030), and still cannot change
  the contents of other users' items (REQ-AD-050).* *Amended by spec 011: there are groups of
  accounts, and the members of a group may change the setups shared with it (REQ-GR-030). The
  owner alone deletes and shares a setup (REQ-GR-031, REQ-GR-032).*
- **The administrator finds a single item's identifier** in the address of the setup's page
  or in the item as the API returns it. No search by name is offered.
- **Users cannot hand over their own items.** Only the administrator transfers ownership.
  Transfer in the app can be added later.
- **Material names stay unique across the whole library** (clarified 2026-12-04,
  REQ-SI-035). Because everything is readable, the message "name already used" reveals
  nothing secret.
- **"Not found" before "forbidden"**: every item can be read anyway, so whether it exists is
  not secret, and the more specific answer is given.
- **Display names are what other users see.** Sign-in names may be e-mail addresses and are
  kept private (REQ-OW-050).
- **No change history.** The platform records who owns an item, not who changed it last. The
  log names the acting account of each change (REQ-OW-053).
- **Jobs and geometry previews**: the job status and the 3D preview stay readable by every
  signed-in user, which matches "everyone can read". Simulation runs and results (issues #45,
  #46) belong to a setup. Their specs must apply this rule to them: anyone can read them, and
  only the setup's owner may start or delete them. *Amended by spec 011, REQ-GR-090: the owner
  and the members of the setup may start, cancel and delete its runs.*
- **Duplicating a setup** (REQ-SI-006) exists since pull request #37 (`duplicateSetup`). This
  feature adds REQ-OW-003 and REQ-OW-011 to it: the duplicate belongs to the user who made it,
  and every signed-in user may duplicate any setup.
- **Projects** (grouping setups) remain a later feature (spec 003).
- **Delivered in two pull requests** (plan.md): PR 1 covers setups and the shared pieces; PR 2
  (#27) covers materials. Until PR 2 was merged, `updateMaterial` and `deleteMaterial` were
  listed as pending in the check of REQ-OW-060 (`backend/tests/ownership_requests.py`,
  `PENDING_PR_2`), and REQ-OW-001, REQ-OW-005, REQ-OW-020, REQ-OW-030, REQ-OW-031 and REQ-OW-043
  were not yet in effect. PR 2 removed the pending list; both PRs are now in effect.
- **Specs 003 and 004 are updated in the same pull request**:
  - spec 003: the assumption "No authentication yet", REQ-SI-002, REQ-SI-036 and the key
    entities Setup and Material;
  - spec 004: the assumptions "One kind of user" and "Ownership is out of scope" (now
    "Ownership").
- **Dependencies**: sign-in and the current account (spec 004), the material library and
  setups (spec 003), the error format and job queue (spec 001), and the screens and theme
  (spec 002).
