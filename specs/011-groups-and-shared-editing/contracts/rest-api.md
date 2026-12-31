# REST API Changes: Groups and Shared Editing

All paths are under `/api/v1`, protected by the session (`include_protected`), and errors are
Problem Details (REQ-BF-005). `backend/openapi.json` and `frontend/src/app/core/api/schema.d.ts`
are regenerated in each PR.

## PR 1 — Version check (REQ-GR-050 … REQ-GR-055)

### Responses

- `getSetup`, `getMaterial` and every successful write to an existing setup or material return
  the header `ETag: "<version>"`.
- `SetupSummary`, `SetupDetail` and `MaterialView` gain:

  | Field | Type |
  |-------|------|
  | `version` | integer ≥ 1 (setups; materials already have it) |
  | `last_changed_by` | string or null (display name) |
  | `last_changed_at` | date-time |

### Requests

Every operation that changes or deletes an existing setup or material reads `If-Match: "<n>"`:

`renameSetup`, `deleteSetup`, `uploadSetupGeometry`, `dismissGeometryImport`, `updatePart`,
`assignPartMaterial`, `removePartMaterial`, `setPartFixation`, `removePartFixation`,
`setPartMovement`, `removePartMovement`, `setPartForce`, `removePartForce`, `createContact`,
`updateContact`, `deleteContact`, `updateMaterial`, `deleteMaterial`, and any later operation of
REQ-OW-061 that is not on the open list.

Not read by: `createSetup`, `duplicateSetup`, `createMaterial`, `copyMaterial`,
`estimateNeoHookeFromHardness`, and the share operations of PR 2/3.

### New answers

| Status | When | Body |
|--------|------|------|
| 400 | `If-Match` malformed or `*`; decided after 404 and 403, like 428 and 412 (REQ-GR-055) | Problem Details, "invalid input" |
| 428 | `If-Match` missing (after the access check) | title "Precondition Required", detail "Send the version of the item in If-Match." |
| 412 | `If-Match` names another version (after the access check) | title "Precondition Failed"; extension members `current_version` (integer), `last_changed_by` (string or null), `last_changed_at` (date-time), `last_changed_by_me` (boolean), `last_change_source` (`request` or `processing`) |

Not read either, because they do not change the setup's inputs (REQ-GR-054): the mesh operations
of spec 009 (start, delete, dismiss) and the run operations of spec 010 (start, cancel, delete,
change settings). Members may call all of them (REQ-GR-090, REQ-GR-091).

## PR 2 — Groups, accounts, sharing of setups

### Accounts

| Operation | Method and path | Answer |
|-----------|-----------------|--------|
| `listAccounts` | `GET /accounts` | 200 `[{id, display_name}]`, active accounts only, sorted by display name (REQ-GR-011) |

### Groups

`GroupSummary = {id, name, member_count, i_am_member, i_am_manager}`
`GroupDetail = GroupSummary + {members: [{account_id, display_name, me, manager, active}]}`;
`me` marks the signed-in account, so that a screen can offer to leave without knowing its own ID.

| Operation | Method and path | Who | Answers |
|-----------|-----------------|-----|---------|
| `listGroups` | `GET /groups` | everyone | 200 `[GroupSummary]`, mine first, then by name |
| `getGroup` | `GET /groups/{group_id}` | everyone | 200 `GroupDetail`, 404 |
| `createGroup` | `POST /groups` `{name}` | everyone (open list) | 201 `GroupDetail`; 409 name taken; 422 name rule |
| `renameGroup` | `PATCH /groups/{group_id}` `{name}` | manager | 200; 403; 404; 409; 422 |
| `deleteGroup` | `DELETE /groups/{group_id}` | manager | 204; 403; 404 |
| `addGroupMember` | `PUT /groups/{group_id}/members/{account_id}` | manager | 200 `GroupDetail` (idempotent); 403; 404 group or account; 422 account deactivated |
| `setGroupManager` | `PATCH /groups/{group_id}/members/{account_id}` `{manager}` | manager | 200; 403; 404; 409 last manager; 422 account deactivated |
| `removeGroupMember` | `DELETE /groups/{group_id}/members/{account_id}` | manager, or the member themself (leave) | 204; 403; 404; 409 last manager |

`403` detail: "Only a manager of this group can change it." `409` last manager: "Name another
manager first, or delete the group." `409` name: "A group named “…” already exists."

### Sharing of setups

| Operation | Method and path | Who | Answers |
|-----------|-----------------|-----|---------|
| `shareSetup` | `PUT /setups/{setup_id}/shares/{group_id}` | owner, member of the group, owner active | 204 (idempotent); 403; 404; 422 group not one of the owner's |
| `unshareSetup` | `DELETE /setups/{setup_id}/shares/{group_id}` | owner, or manager of the group | 204 (idempotent); 403; 404 |

`SetupSummary` and `SetupDetail` gain `owned_by_me`, `may_delete`, `may_share` and
`shared_with: [{id, name}]`. `may_change` now includes members.

### Changed answers

- Member refused for `deleteSetup`, `shareSetup`, `unshareSetup`: 403 with the owner-only detail
  (research R5).
- Outsider refused for any change: unchanged (REQ-GR-033).

## PR 3 — Sharing of materials

`shareMaterial` (`PUT /materials/{material_id}/shares/{group_id}`) and `unshareMaterial`
(`DELETE …`) as for setups; predefined materials and materials without an owner → 422
(REQ-GR-023). `MaterialView` gains the same fields as setups.
