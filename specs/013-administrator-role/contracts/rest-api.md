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

## New operations under `/admin`

Every operation needs the administrator role; otherwise 403 "not allowed" (REQ-AD-007).
"Changes data" means: writes a record entry and a log event (REQ-AD-060, REQ-AD-064,
REQ-AD-068).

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
| `adminTransferOwnership` | `POST /admin/ownership/transfers` | yes | 2 | REQ-AD-030, 032, 034 |
| `adminListGroups` | `GET /admin/groups` | no | 3 | REQ-AD-040 |
| `adminNameGroupManager` | `PUT /admin/groups/{group_id}/managers/{account_id}` | yes | 3 | REQ-AD-041, 042 |
| `adminPreviewGroupDeletion` | `GET /admin/groups/{group_id}/deletion-preview` | no | 3 | REQ-AD-043 |
| `adminDeleteGroup` | `DELETE /admin/groups/{group_id}` | yes | 3 | REQ-AD-043 |
| `adminShareItem` | `PUT /admin/{setups\|materials}/{item_id}/shares/{group_id}` | yes | 3 | REQ-AD-044, 045 |
| `adminUnshareItem` | `DELETE /admin/{setups\|materials}/{item_id}/shares/{group_id}` | yes | 3 | REQ-AD-044, 045 |

No administrator operation lies under `/setups` or `/materials` (research R13).

### Bodies

- `AdminAccountView`: `account_id`, `sign_in_name`, `display_name`, `is_active`,
  `is_administrator`, `must_change_password`, `created_at`, `last_sign_in_at`. No password data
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
- `adminOwnershipOverview`: `{deactivated_owners: [{account_id, display_name, setups,
  materials}], without_owner: {setups, materials}}`.
- `adminListGroups`: the group view of spec 011 plus `has_active_manager`.
- `adminPreviewGroupDeletion`, `adminDeleteGroup`: `{setups: n, materials: n}` (sharings lost).
- `adminListRecord`: `{entries: [{created_at, actor_kind, actor_name, action, target_kind,
  target_name, details, outcome, reason}], next_cursor}`; `limit` 1–200, default 50.

### Refusals

| Status | When | Record |
|--------|------|--------|
| 403 "not allowed" | The caller is not an administrator | none; log event (REQ-AD-067) |
| 404 | The account, group or item does not exist | `refused`, `not_found` |
| 409 | The change would leave no active administrator (REQ-AD-004) | `refused`, `last_administrator` |
| 409 | The administrator's own account (REQ-AD-014) | `refused`, `own_account` |
| 409 | Sign-in name already exists | `refused`, `duplicate_sign_in_name` |
| 409 | Target account deactivated; group has an active manager; account not a member; owner is active; predefined or unowned item (REQ-AD-032, 042, 045) | `refused` with its reason code |
| 422 | Invalid body; password rule not met (the detail names the rule, REQ-AU-052) | `refused`, `password_rule`, for password rules only |

A refusal changes nothing.
