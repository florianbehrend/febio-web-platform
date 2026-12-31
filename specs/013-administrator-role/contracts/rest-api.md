# REST API Changes: Administrator Role

All paths are under `/api/v1`, protected by the session (`include_protected`), and errors are
Problem Details (REQ-BF-005). `backend/openapi.json` and `frontend/src/app/core/api/schema.d.ts`
are regenerated in each PR.

## Changed operations (PR 1)

- `getSession` (REQ-AU-015): the answer gains `is_administrator` (boolean) and
  `must_change_password` (boolean) (REQ-AD-008).
- `changePassword`: clears "must change password". While the account must change its password,
  it refuses a new password equal to the temporary one with 422 (REQ-AD-022). For other
  accounts the operation is unchanged (REQ-AU-028).
- `signIn`: an expired temporary password is refused exactly like a wrong password (REQ-AD-023).
- Every protected operation except `getSession`, `changePassword` and `signOut`: 403 with the
  extension member `code: "password_change_required"` while the account must change its password
  (REQ-AD-021).
- Every operation of this feature refuses a user who is not an administrator with 403 "Not
  allowed" and the extension member `code: "not_administrator"` (REQ-AD-007), so that the
  frontend tells it from other 403 answers, such as a refused cross-site request (REQ-AU-014).

## Changed operations (PR 2)

- Every answer that describes a setup or a material and carries `owner_display_name` gains
  `owner_is_active` (boolean; null for an item without an owner and for a predefined
  material) (REQ-AD-036). Every user who may read the item gets it; it is what the frontend
  uses to offer "Transfer ownership…" and the administrator's "Share" (REQ-AD-086, 087).

## New operations under `/admin`

Every operation needs the administrator role; otherwise 403 "not allowed" (REQ-AD-007).
"Changes data" means: writes a record entry and a log event (REQ-AD-060, REQ-AD-064),
also when the request is refused. The operations marked "no" write neither, also when they
are refused (REQ-AD-068). A grant, revoke, deactivation or reactivation of an account that is
already in the asked state answers 200 with the account, writes no entry and logs
`administration_action` with `outcome` `unchanged` (REQ-AD-069). So does a transfer that moves
nothing: it answers 200 with both numbers 0.

| Operation | Method and path | Changes data | PR | Requirement |
|-----------|-----------------|--------------|----|-------------|
| `adminListAccounts` | `GET /admin/accounts` | no | 1 | REQ-AD-010 |
| `adminCreateAccount` | `POST /admin/accounts` | yes | 1 | REQ-AD-011, 020 |
| `adminSetTemporaryPassword` | `PUT /admin/accounts/{account_id}/temporary-password` | yes | 1 | REQ-AD-012, 020 |
| `adminDeactivateAccount` | `POST /admin/accounts/{account_id}/deactivate` | yes | 1 | REQ-AD-013 |
| `adminReactivateAccount` | `POST /admin/accounts/{account_id}/reactivate` | yes | 1 | REQ-AD-013 |
| `adminGrantAdministrator` | `PUT /admin/accounts/{account_id}/administrator` | yes | 1 | REQ-AD-003 |
| `adminRevokeAdministrator` | `DELETE /admin/accounts/{account_id}/administrator` | yes | 1 | REQ-AD-003, 004 |
| `adminListRecord` | `GET /admin/record?limit=&cursor=` | no | 1 | REQ-AD-062 |
| `adminOwnershipOverview` | `GET /admin/ownership` | no | 2 | REQ-AD-033 |
| `adminPreviewTransfer` | `POST /admin/ownership/transfers/preview` | no | 2 | REQ-AD-031 |
| `adminTransferOwnership` | `POST /admin/ownership/transfers` | yes | 2 | REQ-AD-030, 032, 034, 035 |
| `adminListGroups` | `GET /admin/groups` | no | 3 | REQ-AD-040 |
| `adminNameGroupManager` | `PUT /admin/groups/{group_id}/managers/{account_id}` | yes | 3 | REQ-AD-041, 042 |
| `adminPreviewGroupDeletion` | `GET /admin/groups/{group_id}/deletion-preview` | no | 3 | REQ-AD-043 |
| `adminDeleteGroup` | `DELETE /admin/groups/{group_id}` | yes | 3 | REQ-AD-043 |
| `adminShareSetup` | `PUT /admin/setups/{setup_id}/shares/{group_id}` | yes | 3 | REQ-AD-044, 045, 046 |
| `adminUnshareSetup` | `DELETE /admin/setups/{setup_id}/shares/{group_id}` | yes | 3 | REQ-AD-044, 045 |
| `adminShareMaterial` | `PUT /admin/materials/{material_id}/shares/{group_id}` | yes | 3 | REQ-AD-044, 045, 046 |
| `adminUnshareMaterial` | `DELETE /admin/materials/{material_id}/shares/{group_id}` | yes | 3 | REQ-AD-044, 045 |

No administrator operation lies under `/setups` or `/materials` (research R13).

### Bodies

- `AdminAccountView`: `account_id`, `sign_in_name`, `display_name`, `is_active`,
  `is_administrator`, `must_change_password`, `temporary_password_expires_at` (null without a
  temporary password; REQ-AD-023), `created_at`, `last_sign_in_at`. No password data
  (REQ-AD-010). Sign-in names appear only here (REQ-AD-070).
- `adminCreateAccount`: `{sign_in_name, display_name, temporary_password}` → 201
  `AdminAccountView`.
- `adminSetTemporaryPassword`: `{temporary_password}` → 200 `AdminAccountView`. Passwords are
  accepted only in the body, typed as secrets, and never returned (REQ-AD-016).
- Transfer selection (preview and transfer):
  `{source: {kind: "item", item_kind, item_id} | {kind: "account", account_id} | {kind:
  "no_owner"}, only: "setups" | "materials" | null, to_account_id}`. Answer of both:
  `{setups: n, materials: n}` (REQ-AD-031). A source of the kind `account` must be a
  deactivated account, and one of the kind `item` an item whose owner is deactivated or missing
  (REQ-AD-030); otherwise 409 with the reason `owner_active`, for the preview too.
  `to_account_id` must not be the caller's own account; otherwise 409 with the reason
  `own_account`, for the preview too (REQ-AD-035). `only` is not allowed with a source of the
  kind `item` (422). An `item_id` that names no item of the given `item_kind` is 404.
  An unknown `to_account_id` is 404 "This account does not exist."; an unknown source account
  is 404 "The account whose items you chose does not exist.", so the dialog does not read it as
  being about the new owner.
- `adminPreviewTransfer` reads without row locks: it changes nothing and holds up no edit of
  an item or change of an account (REQ-AD-068). Only `adminTransferOwnership` takes the locks
  of `contracts/module-interfaces.md`, because its checks must hold until it commits. The
  preview and the transfer count with the same condition, so the numbers stated are the numbers
  moved unless the data changes in between (REQ-AD-031, REQ-AD-083).
- `adminOwnershipOverview`: `{deactivated_owners: [{account_id, display_name, setups,
  materials}], without_owner: {setups, materials}}`.
- `adminListGroups`: the group view of spec 011 plus `has_active_manager`.
- `adminPreviewGroupDeletion`, `adminDeleteGroup`: `{setups: n, materials: n}` (sharings lost).
- `adminListRecord`: `{entries: [{entry_id, created_at, actor_kind, actor_name, action,
  target_kind, target_name, details, outcome, reason}], next_cursor}`; `limit` 1–200, default
  50. `next_cursor` is an opaque string, null on the last page.

### Refusals

The column "Record" applies to the operations that change data. A refused list, preview or
read of the record writes no entry and no log event (REQ-AD-068).

| Status | When | Record |
|--------|------|--------|
| 403 "not allowed", `code: "not_administrator"` | The caller is not an administrator | none; log event (REQ-AD-067) |
| 404 | The account, group or item does not exist | `refused`, `not_found` |
| 409 | The change would leave no active administrator (REQ-AD-004) | `refused`, `last_administrator` |
| 409 | The administrator's own account (REQ-AD-014, 035) | `refused`, `own_account` |
| 409 | Sharing with a group of which the administrator is a member (REQ-AD-046) | `refused`, `own_group` |
| 409 | Sign-in name already exists | `refused`, `duplicate_sign_in_name` |
| 409 | Target account deactivated; group has an active manager; account not a member; owner is active; predefined or unowned item (REQ-AD-032, 042, 045) | `refused` with its reason code |
| 422 | Invalid body; password rule not met (the detail names the rule, REQ-AU-052) | `refused`, `password_rule`, for password rules only |

A refusal changes nothing.
