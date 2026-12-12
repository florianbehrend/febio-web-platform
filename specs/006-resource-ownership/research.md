# Research: Resource Ownership

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Date**: 2026-12-07

Each entry records the decision, why it was chosen and what else was considered. Together they
resolve every open technical question in the plan's Technical Context. No new library is needed.

## R1. How the owner is stored

**Decision**: `setup` and `material` each get a nullable column `owner_id uuid` with a
foreign key to `account.id` (`ON DELETE RESTRICT`) and an index. `NULL` means "no owner"
(REQ-OW-005, REQ-OW-006). `material` also gets the check
`ck_material_predefined_has_no_owner: NOT (predefined AND owner_id IS NOT NULL)`
(REQ-OW-043). Existing rows keep `NULL`; the migrations write no owner (REQ-OW-006).

**Rationale**:

- A foreign key by table name is the pattern `setup.geometry_id` already uses between two
  modules (spec 003 data-model.md). It stays an ORM-free link: `simulation_setup` and
  `materials` never import `identity`'s models.
- Accounts are never deleted (spec 004), so `RESTRICT` never fires in normal use. It still
  stops a manual delete from leaving setups with an owner that does not exist.
- The database check makes REQ-OW-043 hold even if the transfer command has a bug.

**Alternatives considered**:

| Option | Why not |
|---|---|
| A separate `ownership(item_kind, item_id, account_id)` table | One table for two modules breaks module ownership of tables, needs a polymorphic key without a foreign key, and adds a join to every read |
| `owner_id NOT NULL` with a "system" account for old items | Spec REQ-OW-006 and REQ-OW-022 define "no owner" as its own state; a fake account would show up in `accounts list` and could be signed in to |
| Owner stored by sign-in name | Sign-in names are private (REQ-OW-050) and are the key users type, not a stable ID |

## R2. Where ownership is checked: in the service, under the row lock

**Decision**: Every service function that changes a setup already starts with
`repo.lock_setup(s, setup_id)` (REQ-SI-096). It changes to
`repo.lock_setup_for_change(s, setup_id, actor)`, which:

1. locks the row (`SELECT … FOR UPDATE`), and raises `SetupNotFound` if it does not exist;
2. raises `NotSetupOwner` unless `setup.owner_id == actor` (`NULL` never matches,
   REQ-OW-022).

Materials get the same pair (`repo.lock_material_for_change`, `NotMaterialOwner`). The
service functions take a keyword-only `actor: uuid.UUID`. The routers pass
`account.account_id` from `Depends(identity.current_account)` and turn `NotSetupOwner` /
`NotMaterialOwner` into `403 Forbidden` Problem Details.

The order of answers is **404 → 403 → 409/422 from the service**. A part or contact that does
not exist is looked up before the owner check, so it answers 404 whoever asks (REQ-OW-023).
FastAPI validates the body before the endpoint runs, so an invalid body still answers 422
before any of these. REQ-OW-060 sends only valid bodies, so this is consistent with the spec.

**Rationale**:

- Checking after the lock is what REQ-OW-024 asks for: a transfer (R6) updates the same row,
  so it waits for the lock, and the check sees the owner at the moment the change is applied.
- One helper per module means one place to get right; a function that changes a setup without
  it is caught by the CI check (R5).
- The upload stores the file only after the check (the check is the first thing under the
  lock), so a refused upload leaves nothing on disk.

**Alternatives considered**:

| Option | Why not |
|---|---|
| A FastAPI dependency that loads the item and checks the owner before the endpoint | Checks in a different transaction from the change: a transfer between the check and the change would be missed (REQ-OW-024) |
| PostgreSQL row-level security | The API uses one database role; RLS would need the account in a session variable on every connection, and Problem Details messages could not be produced from a policy violation |
| Check in the router after a read | Same race as the dependency, and every endpoint would repeat it |

**Deactivated owners (REQ-OW-044)**: deactivating an account ends all its sessions
(REQ-AU-024) and it cannot sign in, so it can never be `actor`. Nobody else matches
`owner_id`. Nothing extra is needed; an integration test proves it.

**Jobs**: the geometry import handler changes a setup without a signed-in user. It is not a
user change and is not checked. It was started by an accepted upload (spec edge case
"Geometry processing is running when the setup is transferred").

## R3. What the API returns: `owner_display_name` and `may_change`

**Decision**: `SetupSummary`, `SetupDetail` and `MaterialView` gain two fields:

- `owner_display_name: string | null`: the owner's display name; `null` means no owner
  (REQ-OW-013). The screens write "no owner", or keep the "predefined" label.
- `may_change: boolean`: `true` exactly when the item's owner is the signed-in account
  (REQ-OW-014).

No account ID and no sign-in name is returned (REQ-OW-050). The display names come from a
new public function of `identity`:
`display_names(account_ids: Collection[UUID]) -> dict[UUID, str]`, with one query per list
response. `simulation_setup` and `materials` may import `identity`'s public surface (layers
contract).

**Rationale**: The screens decide what to offer from `may_change` (REQ-OW-031 to 033) and
filter their default view with it (REQ-OW-035), so they never need an account ID. One query
for all names keeps the list fast.

**Alternatives considered**: an `owner` object `{display_name}` — more nesting for one field.
Returning `owner_id` and comparing with the session in the frontend — that is what REQ-OW-050
forbids.

## R4. The "forbidden" answer and its log event

**Decision**: `403 Forbidden`, `application/problem+json`, title `Forbidden`, with the
details:

- setup: "Only the owner of this setup can change it. Duplicate it to make your own copy."
- material: "Only the owner of this material can change it. Copy it to make your own version."

Every operation that changes an item documents `403` in OpenAPI. The service logs
`ownership_refused` (warning) once per refused change, with `account_id`, `item_kind`
(`setup` | `material`) and `item_id`. It logs nothing else: no names and no request content
(REQ-OW-051). Accepted changes keep their existing events (`setup_changed`,
`material_changed`), which gain `account_id` (REQ-OW-053).

**Rationale**: `403` is what REQ-OW-020/021 call "forbidden", and it is already in
`core.errors._TITLES`. The account ID is not a secret in the log: the log is for the operator,
and sign-in names stay out of it (SC-006).

## R5. The CI check over every write operation (REQ-OW-060, REQ-OW-061)

**Decision**: Two tests, both run by the existing `pytest -m "not e2e"` job:

1. **Contract test** (`tests/contract/test_ownership_coverage.py`, no database). It walks the
   generated OpenAPI description and collects every non-GET operation under
   `/api/v1/materials` and `/api/v1/setups`. It fails, naming the operation, unless the
   operation is either in `OPEN_TO_EVERY_USER` (the fixed list of REQ-OW-061) or has an entry
   in `OWNER_ONLY_REQUESTS`, the table of valid requests the integration test uses. It also
   checks that every owner-only operation documents `403`.
2. **Integration test** (`tests/integration/test_ownership_enforced.py`, real PostgreSQL).
   Anna creates a setup with a geometry, parts, a material assignment, each load and a contact,
   and a material. For each entry of `OWNER_ONLY_REQUESTS`, Bert sends the valid request.
   The test asserts `403`, then that Anna's `getSetup` / `getMaterial` response is unchanged
   (values, `updated_at`, `version`; SC-002), then that exactly one `ownership_refused` event
   was logged (SC-006). Each request is also sent by Anna on a fresh copy, to prove that the
   request is one "the owner's call would accept".

`OWNER_ONLY_REQUESTS` lives in `tests/ownership_requests.py`, so both tests use the same list.

**Rationale**: The contract test is the guard against a forgotten endpoint and runs in
seconds. The integration test proves the refusal end to end. This mirrors
`test_api_protection.py` of spec 004.

**Between the two pull requests**: PR 1 enforces setups only. Its table contains a
`PENDING_PR_2 = {"updateMaterial", "deleteMaterial"}` set that the contract test accepts and
reports. PR 2 removes the set, so the test fails if materials were forgotten.

## R6. The transfer command

**Decision**: A new entry point `python -m febio_platform.app.ownership` in `app`, next to
`app.accounts`, with one sub-command:

```text
transfer --to SIGN_IN_NAME (--item ID | --from SIGN_IN_NAME | --unowned) [--only {materials,setups}]
```

Details are in [contracts/ownership-cli.md](contracts/ownership-cli.md). `app` opens one
`session_scope()`. It resolves the target through `identity.find_account(sign_in_name)`, which
must exist and be active, and the source the same way (it may be deactivated). Then it calls
`materials.transfer_materials(...)` and `simulation_setup.transfer_setups(...)`, both with
`session=` and both returning a count. Everything commits together or not at all
(REQ-OW-042). Each transfer is one `UPDATE … WHERE owner_id IS NOT DISTINCT FROM :source`,
which takes the row locks (REQ-OW-024). `--item` first looks for a setup, then a material.
Predefined materials are excluded by `WHERE NOT predefined`; naming one with `--item` is an
error (REQ-OW-043).

**Rationale**: The command spans two feature modules and `identity`, so it belongs in the
composition root, like the account commands. Passing `session=` is the pattern
`geometry.store_upload` already uses. One transaction makes "nothing changes" true for
every failure.

**Alternatives considered**: adding `transfer` to `app.accounts`. Rejected because that
command is about accounts; the spec says "like", not "part of". An HTTP endpoint for
administrators is out of scope: there are no roles (spec 004).

## R7. The screens

**Decision**:

- **Setup list and material library**: a `mat-slide-toggle` "Show everyone's" (Angular
  Material, already a dependency). By default the list shows the items with
  `may_change || owner_display_name === null` (predefined materials have no owner, so they
  are included). An "Owner" column shows the display name, "no owner" or "predefined". Rename
  and delete, or edit and delete, are shown only when `may_change`. While the default view
  holds no own item, an empty-state text points to "New …" and to the switch (REQ-OW-036). The
  switch state is a component signal and is not stored.
- **Setup workspace**: `SetupStore` gains `readOnly = computed(() => !detail()?.may_change)`.
  Every step binds its inputs' `disabled` and hides its actions from it. The workspace shows a
  banner: "This setup belongs to {owner} (or: has no owner). You can look at everything. To
  change it, duplicate it." with a "Duplicate" button (REQ-OW-033).
- **403 from any change** (REQ-OW-034): the store's central `change()` already turns Problem
  Details into messages at the place of the action. On `403` it also reloads the setup, so
  `may_change` becomes `false` and the screen turns read-only (edge case "Ownership moves
  while a user is editing").
- **Material choice for a part** (REQ-OW-035, PR 2): the same filter and switch in the
  materials step's selection list.

## R8. Order of delivery

**Decision**: Two pull requests on the same plan, as agreed:

| PR | Contents | Closes |
|---|---|---|
| 1 | Migration `0009` (setup owner), `identity.display_names` / `find_account`, setup ownership in service, router and schemas, US3 checks for setups, transfer command for setups, setup screens, spec 003/004 amendments for setups, AGENTS.md | #41 |
| 2 | Migration `0010` (material owner + check), material ownership in service, router and schemas, removal of `PENDING_PR_2`, `--only materials` and material items in the transfer command, library and material-choice screens, spec 003 REQ-SI-036 amendment | #27 |

**Rationale**: Each PR is reviewable alone and keeps CI green. PR 1 builds the shared parts
(R2–R6) once, and PR 2 repeats the pattern for a second table.
