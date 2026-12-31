# Research: Administrator Role in the App

**Feature**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Decisions R1–R16. Each has the decision, the reason and what was considered instead. No new
library is needed, so there is no new ADR.

## R1 Where the code lives

**Decision**: The role and the temporary-password state belong to `identity`, which already owns
accounts and sessions. A new module `administration` owns the administration record and the
operations under `/api/v1/admin`. It sits in its own layer between `app` and the feature
modules, so it may call the public surfaces of `simulation_setup`, `materials`, `groups` and
`identity`, and none of them may import it.

**Rationale**: The administrator's tasks span four modules. A module above them can call each
through its public surface, as the server commands in `app` do today, and the modules below stay
unaware of administration (REQ-AD-050). The module is added by the steps of AGENTS.md, "Adding a
module".

**Alternatives**: Put the admin operations into each module's router: four routers would each
check the role and write the record, and `identity` cannot write a record owned elsewhere. Put
everything into `identity`: `identity` may not import feature modules, so transfer and group
repair could not live there.

## R2 The role in the data

**Decision**: `account.is_administrator` (boolean, default false). No roles table.

**Rationale**: One role with all rights (spec, Assumptions). A boolean is what REQ-AD-001 needs;
a roles table can replace it when a second role appears.

## R3 Who is an administrator is decided per request

**Decision**: `find_valid_session` already reads the account for every protected request.
`CurrentAccount` gains `is_administrator` and `must_change_password` from that read. A new
dependency `identity.require_administrator` refuses with 403 "not allowed" when the flag is
false. Nothing about the role is stored in the session.

**Rationale**: REQ-AD-006 and REQ-AD-007: giving or taking back the role takes effect at the
next request, with no extra query.

## R4 Never without an active administrator

**Decision**: Every change of `is_administrator` or `is_active`, in the app and in the commands,
and every setting of a temporary password first takes one transaction-level advisory lock (`pg_advisory_xact_lock` with a fixed key), then
counts the other active administrators who are not marked "must change password", and refuses
the change if there is none. The advisory lock is taken before any row lock on an account, in
every path: the operations in the app, the commands, `deactivate_account` and
`reactivate_account`. Today `deactivate_account` locks the account row first
(`_account_by_name`, `SELECT … FOR UPDATE`); the order there changes with this feature.

Account rows are locked with `FOR NO KEY UPDATE` (`with_for_update(key_share=True)`), not with
`FOR UPDATE`. No operation changes an account's key, and the weaker lock does not block the
`FOR KEY SHARE` lock that PostgreSQL takes on the acting administrator's row when a record entry
with a foreign key to it is inserted.

A transfer or an administrator's sharing reads the accounts it depends on (the owner of the
items, the source account, the target) with `FOR SHARE`. This conflicts with `FOR NO KEY UPDATE`,
so a deactivation or reactivation of one of them waits for the transfer, and the check "the owner
is deactivated" still holds when the transfer commits (REQ-AD-030). These operations take no
advisory lock and no stronger account lock, so they cannot form a cycle with the changes above.

**Rationale**: REQ-AD-004, REQ-AD-009, SC-005. Two administrators who take the role from each
other at the same moment each hold a row lock on a different account, so row locks alone do not
prevent it. The advisory lock makes these rare changes run one after the other.

One fixed order is needed because a revoke and a deactivation of the same account could
otherwise each hold one lock and wait for the other; PostgreSQL would end one with a deadlock
error, and the caller would get a 500 instead of the refusal of REQ-AD-004.

Setting a temporary password takes the advisory lock and is checked too, because it takes the
account out of the count. Without the lock, A could reset B's password while B takes the role
from A: each change would still see the other administrator counted, and only B with a temporary
password would remain. If A and B reset each other, the second is refused for the same reason.
Setting a permanent password (the server command) and changing the own password only raise the
count and take no advisory lock.

The weaker row lock lets inserts that refer to an account, such as a record entry with its
actor, go on while another transaction changes that account.

An administrator with a temporary password is left out of the count, whether it has expired or
not (issue 186): it is valid today and can expire unused, and nothing checks the rule again then.

**Alternatives**: `SELECT … FOR UPDATE` on all administrator rows: correct, but the set of rows
changes with the role itself. Serializable isolation: needs retry handling that the code base
does not have.

## R5 Deactivation takes the role away

**Decision**: `deactivate_account` sets `is_administrator = false` in the same transaction.

**Rationale**: REQ-AD-005. "Active administrators" is then simply "administrators", and a
reactivated account cannot return with rights nobody remembers.

## R6 Temporary passwords

**Decision**: `account.must_change_password` (boolean, default false) and
`account.temporary_password_set_at` (timestamp, null). The in-app operations set both; the
server command clears both (REQ-AD-024). `changePassword` clears both. Only while the account
is marked, it refuses a new password that verifies against the current hash, which is the
temporary one (REQ-AD-022). For all other accounts REQ-AU-028 stays as it is.

**Rationale**: REQ-AD-020 to REQ-AD-024. The flag is on the account, so it holds for every
session of that account.

## R7 Enforcing "must change password"

**Decision**: `require_session` checks the flag after it has found the account. If it is set and
the operation is not `getSession`, `changePassword` or `signOut`, it raises a 403 Problem Details
with the extension member `code: "password_change_required"`. The three operation ids are a
constant next to `PUBLIC_OPERATION_IDS`. `SessionBeforeBodyMiddleware` treats a marked account
like a missing session for the routes it guards: the application gets an empty body, and
`require_session` answers the 403 (issue 185). None of the three operations is guarded by it.

**Rationale**: REQ-AD-021. `require_session` already guards every protected route
(`include_protected`), so a route added later is covered without any code of its own, and
REQ-AD-093 can test it from the API description.

**Alternatives**: A separate, limited session for the password change: a second session kind in
every check. A middleware: runs before routing and does not know the operation id.

## R8 Expiry of a temporary password

**Decision**: At sign-in, after the password has been verified, an account with
`must_change_password` and `temporary_password_set_at` older than
`TEMPORARY_PASSWORD_VALID_DAYS` (default 7) is refused with the answer of REQ-AU-002. The attempt
counts as a failed sign-in for the rate limit.

**Rationale**: REQ-AD-023. Checking after the verification keeps the timing of REQ-AU-003. The
answer does not reveal that the password was right.

## R9 One transaction for an action and its record entry

**Decision**: An administration operation opens one `session_scope`, calls the public functions
of the other modules with that session, and inserts the record entry before the commit. The
public functions it uses accept `session=`: `identity` gains core functions for accounts that
take an account id and a session and write no log event; the commands use the same functions
(R11, [contracts/module-interfaces.md](contracts/module-interfaces.md)). The transfer functions
and the functions of `groups` already take a session. A refused action is rolled
back, and its "refused" entry is written in a second, short transaction.

**Rationale**: REQ-AD-060: an action that happened is in the record. Spec 011 uses the same
convention for calls inside another module's transaction.

## R10 The administration record

**Decision**: One table `administration_record` in `administration`. It stores the actor's
account and display name, the action code, the kind, identifier and name of what it applied to,
a small JSON object for numbers and second names (for example the new owner), the outcome and a
reason code. Names are stored as text (REQ-AD-061). There is no update or delete path
(REQ-AD-063). Reading is paged by a `bigint` identity, newest first.

**Rationale**: REQ-AD-060 to REQ-AD-063. Storing names keeps an entry readable after a deletion.

## R11 Server commands in the record

**Decision**: The commands `accounts`, `ownership` and `groups` in `app` call
`administration.record_command(session, action, …)` in the transaction of their change. The
entry has no account and the actor kind `server_command`.

`app/ownership.py` already opens its own session. `app/accounts.py` does not: today it calls
`identity.create_account`, `set_password`, `deactivate_account` and `reactivate_account`, which
each open and commit their own transaction and return too little for an entry (a number, or
nothing). With this feature every account command opens one `session_scope`, finds the account
with `identity.account_by_sign_in_name(name, session=…)`, calls the core function of `identity`
and then `record_command` with what the core returned, and logs `account_command` (REQ-AU-063)
after the commit, or with the refusal when the change was refused. The five name-based
functions of `identity` are removed; the command is their only caller in the product code.

**Rationale**: REQ-AD-065. `app` is above `administration`, so the call follows the layers, and
`identity` does not need to know the record.

## R12 Reads write nothing

**Decision**: Only the operations marked "changes data" in
[contracts/rest-api.md](contracts/rest-api.md) write a record entry and the log event of
REQ-AD-064. Lists, previews and reading the record do not.

**Rationale**: REQ-AD-068.

## R13 Paths and the ownership checks

**Decision**: All operations are under `/api/v1/admin`, including the transfer of a single item
and the sharing of an item of a deactivated owner. None is under `/api/v1/setups` or
`/api/v1/materials`.

The app transfers only items whose owner is deactivated or missing (REQ-AD-030): the operation
checks the owner of a single item and the state of a source account in its transaction and
refuses with `owner_active` otherwise. The command stays as broad as it is.

**Rationale**: The checks of REQ-OW-061 and REQ-GR-122 cover the item paths; an administrator
operation there would need answers for owner, member and outsider that make no sense for it.
Under `/admin` the operations are covered by their own table (R14), which answers the point
left open in the review of the spec.

## R14 The CI checks

**Decision**: `backend/tests/administration_requests.py` lists every operation under `/admin`
with a request that would succeed for an administrator. A contract test fails for an operation
in the API description that is not listed (REQ-AD-091). An integration test sends each as a
plain user and as a user who must change the password and expects 403 and an unchanged database
(REQ-AD-090). A second integration test walks every protected operation of the API description
as a user who must change the password (REQ-AD-093). The four-caller tables of spec 011 gain the
caller `administrator_outsider`, whose expected answer is taken from `outsider` (REQ-AD-092).

**Rationale**: The same pattern as `ownership_requests.py`: a new operation cannot be added
without its entry.

## R15 Screens

**Decision**: A new frontend feature folder `features/administration` with four routed parts.
The route uses a guard on `is_administrator` from the session; a second guard on
`must_change_password` sends every route except sign-out to the existing change-password page.
The stores of the four parts are separate. The transfer and share dialogs reuse the dialogs of
specs 006 and 011 where they exist.

**Rationale**: REQ-AD-080 to REQ-AD-089. Guards on the session answer keep the role out of local
storage; the backend refuses in any case.

## R16 Delivery

**Decision**: Three pull requests on this plan.

1. **PR 1** (User Stories 1, 2 and 5): role, commands, accounts, temporary passwords, the
   `administration` module with the record, the screen with "Accounts" and "Record".
2. **PR 2** (User Story 3): ownership in the app, "Ownership".
3. **PR 3** (User Story 4): group repair in the app, "Groups". Needs PR 2 and PR 3 of spec 011.

**Rationale**: PR 1 needs only what is on `main` and removes most of the need for server
commands. PR 3 waits for the groups of spec 011, which are planned but not implemented.
