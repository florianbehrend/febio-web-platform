# Feature Specification: Administrator Role in the App

**Feature Branch**: `013-administrator-role` (spec number 013: 012 is used by the open pull
requests for viewing results and for the AI setup assistant)

**Created**: 2026-12-29

**Status**: Draft

**Input**: User description: "Issue #131: an administrator role inside the app, so the
administrator does not have to use server commands for everyday tasks. Builds on spec 004
(accounts), spec 006 (ownership) and spec 011 (groups)."

## Clarifications

### Session 2026-12-29 (decisions before specifying, issue 131)

- Q: How is the administrator role given and taken back? → A: The first administrator is named
  with a command on the server. After that, administrators give and take back the role in the
  app. The last active administrator cannot lose the role or be deactivated.
- Q: What may an administrator do in the app with setups, materials and groups of other users? →
  A: Repair only, as the server commands do today: transfer ownership, name a manager for a group
  that has no active manager, delete a group, and share or take back the sharing of items whose
  owner is deactivated. An administrator cannot edit or delete other users' setups and
  materials. The owner and member rules of specs 006 and 011 stay as they are.
- Q: When an administrator sets a user's password in the app, must the user change it at the next
  sign-in? → A: Yes. A password set by an administrator in the app is temporary. After signing in
  with it, the user must choose a new password before using the platform.

### Session 2026-12-31 (follow-up of the review of pull request 182, issues 185 and 186)

- Q: Does an administrator who still has a temporary password count as the administrator that
  must remain? → A: No, whether the password has expired or not. If only expired ones were left
  out, the last other administrator could leave while the password is still valid, and nobody
  could administer the platform once it expires (REQ-AD-004).
- Q: Setting a temporary password for an administrator then lowers the count too. Is it checked?
  → A: Yes, in the same way and in the same order as the other changes. An administrator cannot
  set one for themselves (REQ-AD-014), so the refusal is only seen when two administrators act
  at the same moment (REQ-AD-004, REQ-AD-009; review of pull request 188).

## Overview

Today the platform has one kind of user (spec 004). The team member who runs the platform, the
administrator, acts only through commands on the server: accounts (REQ-AU-050), ownership
transfer (REQ-OW-040) and group repair (REQ-GR-100). Every new colleague, forgotten password or
departure therefore needs someone with access to the server.

This feature adds an **administrator role** to accounts. An administrator is a normal user with
one more screen, "Administration", for these everyday tasks:

- **Accounts**: list, create, set a temporary password, deactivate, reactivate, and give or take
  back the administrator role.
- **Ownership**: give items of a deactivated account, items without an owner, or one item another
  owner.
- **Groups**: name a manager for a group that has no active manager, delete a group, and share
  or take back the sharing of an item whose owner is deactivated.
- **Record**: see which administrator did what, and when.

An administrator gets no right to edit or delete other users' setups and materials. The server
commands stay as the way to set the platform up and to recover it.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Manage accounts in the app (Priority: P1)

Carla runs the platform for her team. A new designer, Dan, starts on Monday. Carla opens
"Administration", creates Dan's account with a temporary password and tells him the password.
Dan signs in, is asked to choose his own password, and then works as usual. When Anna forgets
her password, Carla sets a temporary one. When Bert leaves, Carla deactivates his account.

**Why this priority**: Accounts are the task that occurs most often, and today each one needs
access to the server. This story alone removes most of the need for server commands.

**Independent Test**: As an administrator, create an account, sign in with it in another
browser, see that only the password change is offered, change the password and work normally.
Set a temporary password for an account with open sessions and see the sessions end. Deactivate
and reactivate an account.

**Acceptance Scenarios**:

1. **Given** Carla is an administrator, **When** she creates an account with a sign-in name, a
   display name and a temporary password, **Then** the account exists, is active and is marked
   "must change password".
2. **Given** Dan's new account, **When** Dan signs in with the temporary password, **Then** the
   app shows only the screen to choose a new password, and every other request is refused until
   he has chosen one.
3. **Given** Dan has chosen a new password, **When** he continues, **Then** he reaches the page he
   asked for and the account is no longer marked "must change password".
4. **Given** Anna has open sessions, **When** Carla sets a temporary password for her,
   **Then** all of Anna's sessions end and her old password no longer works.
5. **Given** Bert's account with open sessions, **When** Carla deactivates it, **Then** Bert's
   sessions end and he cannot sign in; **When** Carla reactivates it, **Then** he can sign in
   with his password again.
6. **Given** a signed-in user who is not an administrator, **When** they open the address of the
   Administration screen or call one of its operations, **Then** the app shows "page not
   available" and the system refuses the request.
7. **Given** a sign-in name that already exists, or a password that breaks a password rule,
   **When** Carla creates an account, **Then** nothing is created and the screen names the
   problem.

---

### User Story 2 - Give and take back the administrator role (Priority: P1)

Carla goes on holiday and wants Emre to manage accounts meanwhile. She makes Emre an
administrator in the app. After her return she takes the role back. The platform never ends up
without an active administrator.

**Why this priority**: Without it, the role exists only for the one account named on the server,
and a single absence blocks every account task.

**Independent Test**: On a fresh stack, name the first administrator with the command. In the app,
give the role to a second account, sign in as that account and see the Administration screen.
Take the role back and see the screen disappear. Try to take the role from the last active
administrator and see it refused.

**Acceptance Scenarios**:

1. **Given** a stack without an administrator, **When** the operator runs the command that makes
   an account an administrator, **Then** that account sees the Administration screen at its next
   request.
2. **Given** Carla is an administrator, **When** she gives Emre the role, **Then** Emre's next
   request is treated as an administrator's, without signing in again.
3. **Given** Carla and Emre are administrators, **When** Carla takes the role from Emre,
   **Then** Emre's next administration request is refused and his screen no longer offers
   "Administration".
4. **Given** Carla is the only active administrator, **When** she tries to take the role from
   herself, **Then** nothing changes and the screen says that the platform needs at least one
   active administrator. **When** she tries to deactivate her own account, **Then** nothing
   changes and the screen says that this is her own account (REQ-AD-014).
5. **Given** Carla and Emre are the only active administrators, **When** each takes the role
   from the other at the same moment, **Then** one request succeeds, the other is refused, and
   one administrator remains.
6. **Given** Emre is an administrator, **When** his account is deactivated, **Then** he loses
   the role, and reactivating the account does not give it back.

---

### User Story 3 - Transfer ownership in the app (Priority: P2)

Bert has left and his account is deactivated. His setups are visible to everyone but nobody can
change them (REQ-OW-044). Carla opens "Administration", sees that Bert's deactivated account
still owns 4 setups and 2 materials, and transfers them to Anna.

**Why this priority**: It happens with every departure, but less often than account tasks, and
the items stay readable and can be copied in the meantime.

**Independent Test**: Deactivate an account that owns items. As an administrator, see the account
listed with its item counts, transfer all its items to an active account, and see the new owner
change them. Transfer one single item and all items without an owner in the same way.

**Acceptance Scenarios**:

1. **Given** a deactivated account that owns items, **When** Carla opens the ownership part of
   the Administration screen, **Then** it lists the account with the numbers of setups and
   materials it owns, and the number of items without an owner.
2. **Given** Carla chooses "all items of Bert" and Anna as the new owner, **When** she
   confirms, **Then** the screen first states how many setups and materials will move, and after
   the confirmation Anna owns them and the screen reports the numbers moved.
3. **Given** a single setup or material whose owner is deactivated or missing, **When** Carla
   transfers it to an active account, **Then** only that item changes its owner.
4. **Given** the chosen new owner was deactivated in the meantime, **When** Carla confirms,
   **Then** nothing changes and the screen states the reason.
5. **Given** a predefined material, **When** Carla looks for it in the transfer, **Then** it is
   not offered, and a request that names it is refused (REQ-OW-043).
6. **Given** an item that is shared with a group, **When** it is transferred, **Then** its
   sharings stay (REQ-GR-025).
7. **Given** a setup of Anna, whose account is active, **When** Carla asks to transfer it or all
   of Anna's items, to herself or to anyone else, **Then** the system refuses, states that the
   owner is active, and changes nothing.

---

### User Story 4 - Repair groups in the app (Priority: P3)

The only manager of "O-ring team" has left and her account is deactivated. Carla makes Bert,
a member of the group, its manager. A setup of the departed colleague should stay editable for
the team until it gets a new owner, so Carla shares it with the group.

**Why this priority**: It is needed rarely, and the server command of REQ-GR-100 remains.

**Independent Test**: Deactivate the only manager of a group. As an administrator, see the group
marked "no active manager", make a member its manager, and see that member manage the group.
Share an item of a deactivated owner with a group, take the sharing back, and delete a group.

**Acceptance Scenarios**:

1. **Given** a group without an active manager, **When** Carla opens the groups part of the
   Administration screen, **Then** the group is marked "no active manager".
2. **Given** such a group, **When** Carla makes an active member its manager, **Then** that member
   can manage the group.
3. **Given** a group that has an active manager, **When** Carla tries to name another manager,
   **Then** the request is refused: the group's managers decide (REQ-GR-004).
4. **Given** an item whose owner is deactivated, **When** Carla shares it with a group or takes
   a sharing back, **Then** the sharing changes as if the owner had done it.
5. **Given** an item whose owner is active, **When** Carla tries to share it or to take a
   sharing back, **Then** the request is refused: the owner decides (REQ-GR-020).
6. **Given** any group, **When** Carla chooses to delete it, **Then** the screen states how many
   setups and materials lose the sharing, and after the confirmation the group is gone.

---

### User Story 5 - See what administrators did (Priority: P3)

Emre asks why Anna's sessions ended yesterday. Carla opens the record in "Administration" and
sees that Emre himself set a temporary password for Anna at 14:02.

**Why this priority**: Administrators act on other people's accounts and items. The server log
already records this (specs 004, 006, 011), but an administrator without access to the server
cannot read it.

**Independent Test**: Perform one action of each kind as an administrator and one refused action.
Open the record and find each of them with the acting administrator, the time, the action, what
it applied to and the outcome. Set a password with the server command and find that entry
too.

**Acceptance Scenarios**:

1. **Given** administrators have acted, **When** an administrator opens the record, **Then** it
   lists the actions, newest first, each with time, acting administrator, action, the account,
   group or item it applied to, and the outcome.
2. **Given** an account, group or item named in the record was renamed or deleted later,
   **When** the record is shown, **Then** the entry still shows the name it had at the time of
   the action.
3. **Given** a user who is not an administrator, **When** they ask for the record, **Then** the
   request is refused.
4. **Given** any entry, **When** it is shown or exported from the database, **Then** it contains
   no password, temporary or not.

---

### Edge Cases

- **The administrator's own account.** An administrator changes their own password on the screen
  of REQ-AU-037, not in Administration; setting a temporary password for the own account is
  refused. Deactivating the own account is refused in every case, so that nobody locks themselves
  out by mistake.
- **A temporary password is never used.** It stops working after the period of REQ-AD-023
  (7 days unless configured otherwise). The administrator sets a new one.
- **A user with a temporary password opens a deep link.** After choosing the new password the app
  shows the remembered page (REQ-AU-031).
- **A user with a temporary password uses the API directly.** Every request except "who is
  signed in", "change own password" and "sign out" is refused with a reason a client can
  recognise (REQ-AD-021).
- **The role is taken back while the administrator is working.** Sessions stay open; the next
  administration request is refused and the screen says that the role was taken back.
- **An administrator is also owner, manager or member.** The normal rules apply to them like to
  everyone; the role adds only the operations of this spec.
- **An administrator who is an outsider opens another user's setup.** The setup is read-only for
  them, as for every outsider (REQ-GR-033).
- **Two administrators act on the same account at once**, for example one deactivates it while
  the other makes it an administrator. The requests run one after the other; the second is
  checked against the state the first left behind.
- **A transfer is confirmed after the numbers changed**, because the owner created an item in
  between. The transfer moves the items that exist when it runs and reports those numbers.
- **The stack has no administrator**, at first install or after a restore of an old backup. The
  Administration screen is not available to anyone; the command of REQ-AD-002 names one.
- **The last administrator leaves.** The account cannot be deactivated while it is the only
  active administrator, in the app or with the command (REQ-AD-004). Another account is made
  administrator first, in the app or with the command of REQ-AD-002.
- **The only other administrator still has a temporary password.** They do not count yet: the
  role cannot be taken from the first administrator until the other one has chosen a password,
  or the operator has set one with the server command (REQ-AD-004, REQ-AD-024).
- **An action was done with a server command.** It appears in the record with "server command"
  as the actor, because the command does not know which person ran it (REQ-AD-065).
- **The command names a deactivated account as administrator.** Nothing changes and the command
  states the reason.
- **Sign-in names.** Administrators see sign-in names in the account list. All other users still
  never see them (REQ-GR-110).

## Requirements *(mandatory)*

### Functional Requirements

**The role**

- **REQ-AD-001**: The system shall keep for every account whether it is an administrator. A new
  account is not an administrator.
- **REQ-AD-002**: The system shall provide commands on the server, like the account commands of
  REQ-AU-050, that make an active account an administrator and take the role back. The list
  command of REQ-AU-054 shall also show which accounts are administrators.
- **REQ-AD-003**: The system shall let an administrator give the administrator role to any active
  account and take it back from any account.
- **REQ-AD-004**: If a request or a command would take the administrator role from an account,
  deactivate an administrator, or set a temporary password for an administrator who has none, and
  no other active administrator who is not marked "must change password" would remain, then the system shall change nothing and shall state that at least one
  active administrator whose password is not temporary is needed. An administrator with a
  temporary password does not count, because that password can expire unused (REQ-AD-023).
- **REQ-AD-005**: When an account is deactivated, the system shall take the administrator role
  from it. Reactivating the account shall not give the role back.
- **REQ-AD-006**: The system shall decide whether the sender of a request is an administrator
  when the request is handled, from the account's current state, so that giving or taking back
  the role takes effect at the account's next request without a new sign-in.
- **REQ-AD-007**: If a signed-in user who is not an administrator calls an operation of this
  feature, then the system shall refuse it with a "not allowed" error and change nothing.
- **REQ-AD-008**: When the system answers who is signed in (REQ-AU-015), it shall also state
  whether the account is an administrator and whether it must change its password.
- **REQ-AD-009**: The system shall apply changes to the administrator role and to the active
  state of accounts, and the setting of temporary passwords, one after the other, so that concurrent requests cannot together break
  REQ-AD-004.

**Accounts**

- **REQ-AD-010**: The system shall let an administrator list all accounts with sign-in name,
  display name, active or deactivated, administrator or not, "must change password" or not,
  created time and last sign-in time, and no password data.
- **REQ-AD-011**: The system shall let an administrator create an account with a unique sign-in
  name (REQ-AU-004), a display name and a temporary password that meets the password rules
  (REQ-AU-052).
- **REQ-AD-012**: The system shall let an administrator set a temporary password for any account
  other than their own. When it is set, the system shall end all sessions of that account
  (REQ-AU-024).
- **REQ-AD-013**: The system shall let an administrator deactivate any account other than their
  own, and reactivate any deactivated account. Deactivation ends the account's sessions
  (REQ-AU-024).
- **REQ-AD-014**: If an administrator tries to deactivate their own account or to set a temporary
  password for it, then the system shall refuse the request and state the reason.
- **REQ-AD-015**: The system shall keep REQ-AU-055: users cannot create accounts themselves.
- **REQ-AD-016**: The operations of REQ-AD-011 and REQ-AD-012 shall accept the password only in
  the request body, and the system shall never return or display it afterwards.

**Temporary passwords**

- **REQ-AD-020**: When an administrator creates an account or sets a password in the app, the
  system shall mark the account "must change password".
- **REQ-AD-021**: While the signed-in account is marked "must change password", the system
  shall refuse every request to a protected operation (REQ-AU-011) except "who is signed in",
  "change own password" (REQ-AU-028) and "sign out", with an error that states that the password
  must be changed first. An upload that is refused for this reason shall be refused before its
  body is read, as one without a session is (REQ-AU-010).
- **REQ-AD-022**: When an account marked "must change password" changes its password under
  REQ-AU-028, the system shall remove the mark. The new password shall differ from the temporary
  one.
- **REQ-AD-023**: If a temporary password has not been replaced within 7 days after it was set,
  then the system shall refuse sign-in with it in the same way as an incorrect password
  (REQ-AU-002). The period shall be configurable through an environment variable, and the
  system shall tell the administrator when a temporary password stops working.
- **REQ-AD-024**: A password set with the server command of REQ-AU-050 is not temporary, and
  setting it removes the mark. The command stays the way to recover access when no administrator
  can sign in.

**Ownership**

- **REQ-AD-030**: The system shall let an administrator transfer ownership of items whose owner
  is deactivated or missing to an active account: one such material or setup, all items of a
  given deactivated account, or all items without an owner; the last two can be limited to
  materials or to setups.
- **REQ-AD-031**: The system shall let an administrator ask, before a transfer, how many setups
  and materials the chosen selection contains, and shall report after the transfer how many of
  each it moved (REQ-OW-041).
- **REQ-AD-032**: If the target account does not exist or is deactivated, the source account
  does not exist or is active, the item does not exist, is a predefined material or has an
  active owner, then the system shall change nothing and shall state the reason (REQ-OW-042,
  REQ-OW-043).
- **REQ-AD-033**: The system shall let an administrator list the deactivated accounts that own
  items, with the numbers of setups and materials each owns, and the numbers of setups and
  materials without an owner.
- **REQ-AD-034**: A transfer shall keep the sharings of the items (REQ-GR-025) and shall apply to
  all chosen items or to none.
- **REQ-AD-035**: If the target account of a transfer in the app is the acting administrator's
  own account, then the system shall change nothing and shall state the reason.
- **REQ-AD-036**: The system shall state, with every setup and material it describes to a user
  who may read it, whether the account of its owner is active.

**Groups**

- **REQ-AD-040**: The system shall let an administrator list all groups with the information of
  REQ-GR-010 and with a mark for every group that has no active manager.
- **REQ-AD-041**: While a group has no active manager, the system shall let an administrator make
  an active member of that group its manager.
- **REQ-AD-042**: If an administrator tries to name a manager for a group that has an active
  manager, or names an account that is deactivated or not a member of the group, then the system
  shall refuse the request and state the reason.
- **REQ-AD-043**: The system shall let an administrator delete any group. Before the deletion it
  shall be possible to ask how many setups and materials lose the sharing, and the answer to the
  deletion shall report these numbers (REQ-GR-102).
- **REQ-AD-044**: While the owner of an item is deactivated, the system shall let an
  administrator share the item with any group and take back any of its sharings, subject to
  REQ-GR-023.
- **REQ-AD-045**: If an administrator who is not the owner tries to share an item whose owner is
  active, or to take back one of its sharings, then the system shall refuse the request as for
  every other user (REQ-GR-021).
- **REQ-AD-046**: If an administrator who is not the owner tries to share an item with a group
  of which they are a member, then the system shall refuse the request and state the reason.

**No further rights**

- **REQ-AD-050**: The administrator role shall not change the answers of any operation that
  changes or deletes a setup or a material, or that changes a group, other than the operations
  of this feature. An administrator who is an outsider of an item is refused like every outsider
  (REQ-GR-033); an administrator who is not a manager of a group is refused like every
  non-manager (REQ-GR-009).
- **REQ-AD-051**: The server commands of REQ-AU-050, REQ-OW-040 and REQ-GR-100 shall stay
  available. Their behaviour is unchanged except as REQ-AD-004, REQ-AD-005, REQ-AD-024 and
  REQ-AD-065 state.

**Record and logs**

- **REQ-AD-060**: When an administrator calls an operation of this feature that changes an
  account, the administrator role, ownership, a group or a sharing, the system shall store one
  entry in the administration record with the time, the acting administrator,
  the action, the account, group or item it applied to, the numbers moved or affected where the
  action has them, and the outcome (done, or refused with the reason).
- **REQ-AD-061**: An entry shall keep the display names and the item or group names as they were
  at the time of the action, so that it stays readable after a rename or a deletion.
- **REQ-AD-062**: The system shall let an administrator read the administration record, newest
  first, in pages, and shall refuse every other user.
- **REQ-AD-063**: The system shall offer no operation that changes or deletes an entry of the
  administration record.
- **REQ-AD-064**: When an operation named in REQ-AD-060 completes or is refused, the system
  shall write one structured log event with the acting account, the action, the identifiers of
  what it applied to and the outcome, and no names (REQ-AU-063, REQ-OW-052, REQ-GR-114).
- **REQ-AD-065**: When a command of REQ-AD-002, REQ-AU-050, REQ-OW-040 or REQ-GR-100 changes
  an account, the administrator role, ownership, a group or a sharing, the system shall write
  one entry in the administration record with "server command" as the actor, next to the log
  event the command already writes. The commands of REQ-AD-002 shall write such a log event too.
- **REQ-AD-066**: The system shall never write a password, temporary or not, to the
  administration record, to logs, to error responses or to the API description (REQ-AU-064).
- **REQ-AD-067**: When a request is refused under REQ-AD-007 or REQ-AD-021, the system shall
  write one structured log event with the acting account and the operation.
- **REQ-AD-068**: Lists, the numbers asked before a transfer or a deletion, and reading the
  record shall write no entry in the administration record, also when such a request is
  refused.
- **REQ-AD-069**: When an operation of REQ-AD-060 or a command of REQ-AD-065 grants or revokes
  the administrator role, deactivates or reactivates an account that is already in the asked
  state, the system shall answer as if the operation succeeded, shall write no entry in the
  administration record, and shall write the log event of REQ-AD-064 or REQ-AU-063 with the
  outcome `unchanged`.

**Privacy**

- **REQ-AD-070**: The system shall show sign-in names only to administrators, in the operations
  of this feature. For all other users REQ-GR-110 stays as it is.

**Screens**

- **REQ-AD-080**: While the signed-in user is an administrator, the main navigation shall offer
  "Administration". For every other user it shall not, and the address of the screen shall show
  "page not available".
- **REQ-AD-081**: The Administration screen shall have the parts "Accounts", "Ownership",
  "Groups" and "Record", each with its own address.
- **REQ-AD-082**: "Accounts" shall list the accounts of REQ-AD-010 and offer to create an
  account, set a temporary password, deactivate, reactivate, and give or take back the
  administrator role. It shall not offer the actions that REQ-AD-004 and REQ-AD-014 refuse for
  the administrator's own account, nor the administrator role for a deactivated account
  (REQ-AD-003), and shall say why.
- **REQ-AD-083**: Before an account is deactivated, the role is taken back, a transfer runs or a
  group is deleted, the screen shall ask for confirmation and state what will happen, with the
  numbers of REQ-AD-031 and REQ-AD-043 where they apply.
- **REQ-AD-084**: The fields for a temporary password shall hide the input, shall offer to show
  it, and shall state the password rules. After the account is created or the password is set,
  the screen shall not show the password again.
- **REQ-AD-085**: While the signed-in account is marked "must change password", the app shall
  show only the screen to choose a new password and the sign-out control, shall say why, and
  after the change shall show the remembered page (REQ-AU-031).
- **REQ-AD-086**: "Ownership" shall show the list of REQ-AD-033 and offer the transfers of
  REQ-AD-030. The setup screen and the material library shall offer an administrator "Transfer
  ownership" for a single item whose owner is deactivated or missing (REQ-AD-036). The choice of
  the new owner shall not offer the administrator's own account (REQ-AD-035).
- **REQ-AD-087**: "Groups" shall show the list of REQ-AD-040 and offer the actions of REQ-AD-041
  and REQ-AD-043. For an item whose owner is deactivated, the "Share" dialog of REQ-GR-073 shall
  be available to an administrator, without the groups of which the administrator is a member
  (REQ-AD-046).
- **REQ-AD-088**: When a request of the Administration screen is refused because the role was
  taken back, the screen shall say so and show the start page.
- **REQ-AD-089**: The screens of this feature shall follow the accessibility and theme behaviour
  of spec 002 and the design language of spec 007.

**Quality gates**

- **REQ-AD-090**: When CI runs, an automated check shall call every operation of this feature as
  a signed-in user who is not an administrator and as a user who must change the password, and
  shall fail unless every call is refused and nothing changed.
- **REQ-AD-091**: When CI runs and an operation under the administration part of the API has no
  entry in the check of REQ-AD-090, CI shall fail and name the operation.
- **REQ-AD-092**: The checks of REQ-GR-120 and REQ-GR-121 shall each gain one more caller, an
  administrator who is an outsider of the item or not a member of the group, and shall fail
  unless that caller gets the answer declared for an outsider (REQ-AD-050).
- **REQ-AD-093**: When CI runs, an automated check shall call every protected operation of the
  API description (REQ-AU-011), except the three of REQ-AD-021, as a user who must change the
  password, and shall fail unless every call is refused.
- **REQ-AD-094**: When CI runs, the tests for this feature shall run with the existing gates:
  lint, type checks, boundary checks, and coverage at or above 70% for backend and frontend.

### Key Entities

- **Account** (spec 004), with two new facts: whether it is an administrator, and whether it
  must change its password together with the time the temporary password was set.
- **Administration record entry**: One action of an administrator or of an administrator
  command. Has a time, an actor (an account, or "server command"), an action, what it applied
  to (account, group or item, with the name at that time), numbers where the action has them,
  and an outcome. Entries are never changed or deleted.
- **Ownership transfer** (spec 006) and **group repair** (spec 011): unchanged; they gain the
  administrator in the app as a second caller next to the server command.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: An administrator creates an account for a new colleague in under 1 minute, without
  access to the server.
- **SC-002**: A new user gets from the first sign-in with a temporary password to the start page
  in under 1 minute.
- **SC-003**: After a colleague leaves, an administrator deactivates the account and gives all of
  its items a new owner in under 2 minutes.
- **SC-004**: In the automated checks, 100% of the administration operations refuse a user who
  is not an administrator, and 100% of the operations that change setups, materials and groups
  give an administrator the same answer as any other outsider.
- **SC-005**: At no time after the first administrator was named does the platform have zero
  active administrators; the automated tests include the concurrent case.
- **SC-006**: Every administrator action of the test run is found in the administration record
  with actor, time, target and outcome, and no entry contains a password.
- **SC-007**: None of the everyday tasks of this spec (accounts, role, transfer, group repair)
  needs a server command once the first administrator exists.

## Assumptions

- **This spec amends earlier ones.** Spec 004: "the administrator role exists only as access to
  the server" no longer holds, REQ-AU-015 gains two facts (REQ-AD-008) and REQ-AU-054 one column
  (REQ-AD-002). Spec 006: "nobody but the owner can change an item, including the administrator
  inside the app" stays true for contents; ownership transfer of items whose owner is
  deactivated or missing is now also possible in the app.
  Spec 011: "no administrator role in the app" is replaced by this spec, and REQ-GR-110 gains the
  exception of REQ-AD-070. The three specs carry a note that points here.
- **Administrators are trusted team members**, a handful at most. There is one administrator
  role with all rights of this spec; finer roles (for example "may only manage accounts") are
  out of scope.
- **What this trust covers.** The app closes the direct ways to a colleague's items: an
  administrator cannot transfer items to their own account (REQ-AD-035) or share them with a
  group of their own (REQ-AD-046), also not after deactivating the owner. Indirect ways remain
  and are accepted: an administrator can set a temporary password for a colleague and sign in
  as them, or deactivate a colleague and transfer the items to a third account. Every such
  step is in the administration record with the administrator's name (REQ-AD-060), a reset
  ends the colleague's sessions and their password stops working, so it does not go unnoticed.
  An administrator who should own orphaned items gets them from another administrator or
  through the command.
- **An administrator tells the user the temporary password outside the platform.** The platform
  still sends no e-mails (spec 004).
- **The app's ownership transfer is narrower than the command.** The command of REQ-OW-040 may
  move the items of any account. In the app an administrator can transfer only items whose
  owner is deactivated or missing (REQ-AD-030). Otherwise an administrator could move an active
  colleague's item to their own account and then change or delete it, which REQ-AD-050 rules
  out. An item of an active owner changes its owner only through the command, as today.
- **The app's group repair is narrower than the command.** The command of REQ-GR-100 may share
  any owned item and name a manager in any group; in the app an administrator may do so only
  where the owner or all managers are deactivated. The wider case stays with the command.
- **Deleting any group is allowed** although it is more than repair, because the command allows
  it today and a group holds no data of its own; items only lose the sharing.
- **Deleting accounts stays impossible** (spec 004), and so does changing a sign-in name or a
  display name in the app; both can be added later.
- **Deleting or editing other users' items is out of scope.** To remove an item of a departed
  colleague, the administrator transfers it to an account that then deletes it as its owner.
- **The administration record is not the history of changes of setups and materials**; that is
  issue #132. The record covers only the operations of this spec.
- **The record is kept without a time limit** in this version; its size is small (a few entries
  per week).
- **No second factor and no re-entering of the own password** before administrator actions. The
  session rules of spec 004 apply; this can be tightened later.
- **Depends on** spec 004 (accounts, sessions, password rules), spec 006 (ownership and
  transfer), spec 011 (groups, sharing, the checks of REQ-GR-120 and REQ-GR-121), spec 002 and
  spec 007 (screens).
