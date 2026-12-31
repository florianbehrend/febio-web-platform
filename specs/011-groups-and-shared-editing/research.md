# Research: Groups and Shared Editing

**Feature**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md) · **Date**: 2026-12-18

Each decision names the requirements it serves. No NEEDS CLARIFICATION items remain.

## R1 Where groups live

**Decision**: A new module `febio_platform.groups`, in a new layer between the feature modules and
`identity`:

```text
app → simulation_setup : results : projects → jobs : solver_adapter : geometry : materials
    → groups → identity → core
```

It owns the `account_group` and `group_member` tables, the group API and the membership
queries that the features need (`groups_of`, `is_manager`, `group_refs`). It imports only
`identity` and `core`.

**Rationale**: `materials` may import no other feature module (ADR-006), yet it must ask "is
this account in a group this material is shared with?". A layer below the features lets both
`materials` and `simulation_setup` use the public surface of `groups` without breaking that
rule. Groups are about accounts, not about setups, so the dependency points the right way.

**Alternatives considered**: Putting groups inside `identity` (rejected: `identity` is
"accounts, sessions and sign-in", and its contract in spec 004 would grow a second purpose).
A feature-level module (rejected: `materials` could not import it). Duplicating membership
queries in each feature (rejected: two copies of a security rule).

## R2 Where sharings are stored

**Decision**: Each feature owns its sharing table: `setup_share(setup_id, group_id)` in
`simulation_setup` and `material_share(material_id, group_id)` in `materials`, with foreign keys
to `setup`/`material` and to `account_group`, both `ON DELETE CASCADE`.

**Rationale**: The item's module decides access and already holds the row lock, so the
sharing is read in the same transaction (R3). Cascading on the group's key removes every
sharing when a group is deleted (REQ-GR-008) without `groups` knowing the features. Cascading on
the item's key removes the sharings of a deleted item.

**Alternatives considered**: One polymorphic `item_share(kind, item_id, group_id)` table in
`groups` (rejected: no foreign key to the item, and `groups` would need to know item kinds).

## R3 When access is decided, and why no lock on groups is needed

**Decision**: Every change keeps the order of spec 006: lock the item row (`SELECT … FOR
UPDATE`), return "not found" if it is missing, then decide access by reading `owner_id`, the
item's sharings and the actor's memberships in the same transaction, then check the version
(R6), then write. Membership changes lock the group row (R9) but take no lock on items.

**Rationale**: PostgreSQL runs at READ COMMITTED, so each statement sees what was committed
before it started. A change that reads the memberships after taking the item lock is either
before a concurrent removal (the removal has not committed: the change is applied and is
ordered before it) or after it (the change sees the removal and is refused). Either order is a
valid "one after the other" (REQ-GR-034). Sharing and unsharing take the item lock themselves
(REQ-GR-026), so they serialise with changes like transfers do today (REQ-OW-024).

**Alternatives considered**: Locking the group rows of every sharing on each change (rejected:
more locks and a risk of deadlocks for no gain in correctness).

## R4 One access decision, three kinds of action

**Decision**: `core/ownership.py` gains a pure function and two enums:

```text
Access = OWNER | MEMBER | OUTSIDER
Need   = CHANGE | DELETE | SHARE
decide(owner_id, shared_group_ids, actor, actor_group_ids) -> Access
allows(access, need, *, owner_active) -> bool
```

- `CHANGE`: OWNER or MEMBER (members keep changing while the owner is deactivated,
  REQ-GR-035; spec 006 lets a deactivated owner's items be changed by nobody, which still holds
  for an owner who is deactivated because they cannot sign in).
- `DELETE`, `SHARE`: OWNER only, and never while the owner is deactivated (REQ-GR-035).
- Taking back a sharing with group G: OWNER, or a manager of G (REQ-GR-022), checked by
  `groups.is_manager`.
- Items without an owner: always OUTSIDER (REQ-GR-036).

`lock_setup_for_change` and `lock_material_for_change` take `need=` and `expected_version=`
and raise the matching error. *Changed in PR 2:* `check_owner` is gone; `check_access(…, need)`
takes its place, so no caller can compare the owner without the sharings. `decide` does not take
the owner's state, because it changes nothing about what the actor is to the item; `allows` does.

**Rationale**: One small, unit-tested table instead of comparisons spread over 20 service
functions. `core` stays free of feature imports: the function takes plain IDs.

## R5 Refusal messages

**Decision**: Outsiders keep `NotSetupOwner` / `NotMaterialOwner` and their exact Problem Details
(status 403, same title and detail as today, REQ-GR-033). Members refused for `DELETE` or `SHARE`
get a new `OwnerOnlyAction(kind, action)` → 403 with detail "Only the owner can delete this
setup." or "Only the owner can change who this setup is shared with." (materials alike).
Group refusals use `NotGroupManager` → 403 "Only a manager of this group can change it.", and
`LastManager` → 409 "Name another manager first, or delete the group." No message names a group.

**Rationale**: SC-003 compares outsider refusals byte for byte with today's.

## R6 Item version: storage and how a request names it

**Decision**:

- `setup.version` (new, integer, starts at 1) and the existing `material.version`. Both gain
  `last_changed_by` (nullable account FK) and use the existing `updated_at` as the time of the
  last change.
- `repo.touch(setup, actor)` (already called on every change of a setup) raises the version and
  sets `last_changed_by`. The material service does the same where it raises `version` today.
- Scope: the version covers the setup's inputs only (REQ-GR-050). The operations of the mesh
  (spec 009) and of runs (spec 010) under `/api/v1/setups/{id}/…` skip the `If-Match` check, and
  their handlers do not call `repo.touch`. In `ownership_requests.py` each entry gains
  `needs_version: bool`; the mesh and run operations set it to `False` (REQ-GR-123).
- `setup.last_change_source` (`request` or `processing`) is set by `touch`; the import job passes
  `processing`. The 412 body adds `last_changed_by_me` and `last_change_source`, so the screen can
  word REQ-GR-075 without account IDs.
- The geometry upload: `_start_geometry_upload` stores the pending geometry and touches the
  setup in a first transaction, then submits the import job. When the queue is unavailable
  (503), the second transaction that resets `pending_geometry_id` touches the setup again. A
  committed version is never lowered: someone may have read it, and the next change would give
  the same number to another state, so that a change made on the first would overwrite it
  (REQ-GR-053). The uploader's next change is then made on an old version; the screens read the
  setup first after any answer that does not prove a refusal (REQ-GR-083).
- `getSetup`, `getMaterial` and every successful write return `ETag: "<version>"` (a strong
  validator). Every item in a response also carries `version`, because list responses cannot
  carry one header per item.
- Every write to an existing setup or material (all operations of REQ-OW-061 except the open
  list) reads `If-Match`. A small dependency in `core/http_preconditions.py` parses it into
  the version, `None` or "malformed"; a malformed value or `*` is 400 invalid input, raised
  after the access decision like the refusals below.
- The service compares after the access decision (REQ-GR-055): `None` → 428 Precondition
  Required, other version → 412 Precondition Failed with extension members `current_version`,
  `last_changed_by` (display name or null) and `last_changed_at`.

**Rationale**: `If-Match`/`ETag` with 412 and 428 is the standard (RFC 9110 §13.1.1, RFC 6585 §3),
needs no new dependency, and works for multipart uploads, where a version field in the body
would not. Checking the header in the service rather than in the dependency keeps outsiders'
refusals unchanged (an outsider script without `If-Match` still gets 403, not 428). Reusing
`material.version` avoids a second counter; it already rises on every change of a material.

**Alternatives considered**: A `version` field in each request body (rejected: not possible for
`DELETE` and uploads without changing every schema). `updated_at` as the validator (rejected:
timestamps can tie). Weak ETags (rejected: `If-Match` requires strong comparison).

## R7 Changes made by background processing

**Decision**: `GeometryImportParams` gains `requested_by: UUID`. The import job already calls
`repo.touch(setup)` after it writes parts; it now passes `requested_by`, so the version rises and
"last changed by" names the account that uploaded (REQ-GR-051).

**Rationale**: The job changes what a member sees, so a change based on the state before the
parts arrived must be refused (spec User Story 1, scenario 4). Jobs submitted before the deploy
have no `requested_by`; the field defaults to `None` and the change is recorded without an
account.

## R8 What the API returns per item

**Decision**: `SetupSummary`, `SetupDetail` and `MaterialView` gain `owned_by_me`, `may_delete`,
`may_share`, `shared_with: [{id, name}]`, `version` (setups; materials already have it),
`last_changed_by` (display name or null) and `last_changed_at`. `may_change` keeps its name and
now means owner or member (REQ-GR-060).

The screens' default view (REQ-GR-070) becomes "`may_change` or no owner or predefined": an item
the user may change is either their own or shared with one of their groups. `own-items.ts`
keeps its shape; only the label logic uses `owned_by_me`.

**Rationale**: No new filter parameter (as decided in spec 006). Account IDs stay out of item
responses; only group IDs and display names are added.

## R9 Group consistency

**Decision**: Every group change locks the `account_group` row first. "At least one manager"
(REQ-GR-007) is checked after the lock by counting managers. Names are unique through a unique
index on `lower(name)`; the service trims the name and maps the index violation to 409
"A group named … already exists." (REQ-GR-003).

**Rationale**: Two managers who both step down at once are applied one after the other, and the
second is refused.

## R10 Choosing accounts

**Decision**: A new operation `listAccounts` (`GET /api/v1/accounts`) in the `identity` router
returns `[{id, display_name}]` for active accounts, sorted by display name. Sign-in names are
never returned (REQ-GR-011, REQ-GR-110). Group member lists return `{account_id, display_name,
manager, active}`.

**Rationale**: The smallest change that lets a manager pick an account. It is protected like every
other operation (`include_protected`).

## R11 Listing the items shared with a group

**Decision**: No new endpoint. The group page reads `listSetups` and `listMaterials` (which
already return every item, REQ-OW-010) and filters by `shared_with`. The delete confirmation
(REQ-GR-079) counts from the same lists. The administrator command (R13) counts in the
composition root, which may call every feature.

**Rationale**: `groups` sits below the features and cannot ask them for items (R1). The lists
are small (hundreds of items, plan Scale).

## R12 Checks in CI

**Decision**: `backend/tests/ownership_requests.py` is restructured:

- `ITEM_WRITE_REQUESTS: dict[str, ItemWriteRequest]` replaces `OWNER_ONLY_REQUESTS`. Each entry
  keeps the request and adds `expect: dict[Caller, int]` for the four callers `OWNER`, `MEMBER`,
  `OUTSIDER`, `OTHER_GROUP_MEMBER` (REQ-GR-120). Owner-only actions (`deleteSetup`,
  `deleteMaterial`, the share operations) expect 403 for `MEMBER`.
- `GROUP_WRITE_REQUESTS` does the same for `MANAGER`, `MEMBER`, `NON_MEMBER` (REQ-GR-121).
- The contract test fails for any write operation under `/api/v1/setups`, `/api/v1/materials`
  or `/api/v1/groups` that is in neither table nor the open list (REQ-GR-122). `createGroup`
  joins the open list (`OPEN_TO_EVERY_USER`): it has no group yet, so the manager/member
  callers mean nothing for it. This amends the fixed list of REQ-OW-061 in spec 006, listed in
  the plan's Constitution Check.
- A new integration test sends every item write once without `If-Match` (428) and once with an
  old version (412), and checks the item is unchanged (REQ-GR-123).

The integration fixture builds Anna's setup and material, the group "O-ring team" with Bert, a
second group with Dora, and Clara with no group.

## R13 The administrator command

**Decision**: `python -m febio_platform.app.groups` in the composition root, next to `accounts`
and `ownership`, with subcommands `list`, `make-manager`, `delete`, `share`, `unshare`
([contracts/groups-cli.md](contracts/groups-cli.md)). It calls the public surfaces of `groups`,
`simulation_setup` and `materials` through `share_as_administrator` /
`unshare_as_administrator`, which skip the access decision of R4 and the "owner's own groups"
rule of REQ-GR-020: the command shares any item that has an owner and is not predefined with any
group, and takes back any sharing, whether the owner is active or deactivated (REQ-GR-100). It
is mainly needed for deactivated owners, but is not limited to them.

## R14 Simulation runs

**Decision**: No code in this feature; runs do not exist yet. `simulation_setup` exports
`may_start_runs(setup_id, actor) -> bool` (the `CHANGE` decision of R4), and #45 uses it for
"start", "cancel", "delete" and changing the settings of an incomplete run (REQ-GR-090, which
matches REQ-RN-050 of spec 010). Deleting runs is no longer owner-only, as the comment on #45 of
2026-12-18 still says.

## R15 Frontend

**Decision**:

- `core/api/api-client.ts` gains an `ifMatch(version)` option. The setup store
  (`features/setups/setup.store.ts`) keeps the setup's last known `version` and sends it with
  every write; the material library does the same per material.
- `core/api/problem.ts` recognises 412 and returns the extension members. A shared
  `stale-version` banner component shows REQ-GR-075's message with "Discard my changes and
  reload".
- A new `features/groups/` folder: group list, group page, create/rename dialog, add-member
  dialog, "Share with this group" dialog. A new route `groups` and `groups/:groupId`, and a
  "Groups" entry in the navigation.
- `features/shared/share-dialog/` is used from the setup list, the setup workspace header and
  the material library.
- No new library; existing Angular Material components (dialog, checkbox, tabs, list) only.

**Client side (REQ-GR-083)**: the setup store keeps one queue of writes per item. A write is sent
only after the previous answer has arrived and uses the version from that answer; a 412 stops the
queue and discards the queued writes with the banner.

## R16 Migrations and numbering

**Decision**: Three migrations, `NNNN_item_version.py` (PR 1), `NNNN_groups_and_setup_share.py`
(PR 2) and `NNNN_material_share.py` (PR 3). Each takes the next free number on `main` when its PR
is opened. Mesh generation (spec 009, pull request 138) already uses `0014_setup_mesh` and
`0015_geometry_revolution`, so fixed numbers here would collide.

## R17 Delivery

**Decision**: Three pull requests on this plan:

1. **PR 1, version check** (User Story 1): R6, R7, the 412/428 handling in the screens, the
   version integration test, spec 003 amendments. Groups do not exist yet.
2. **PR 2, groups and shared setups** (User Stories 2, 3, 5 for setups, 6): `groups` module,
   `listAccounts`, `setup_share`, access decision R4, CI tables R12, groups screens, share
   dialog for setups, the command, spec 006 amendments for setups and the run rule.
3. **PR 3, shared materials** (User Story 4): `material_share`, the material library's share
   action and labels, the remaining spec 006 amendments.

Each PR is green on its own. PR 1 is useful alone (two tabs no longer overwrite each other).
