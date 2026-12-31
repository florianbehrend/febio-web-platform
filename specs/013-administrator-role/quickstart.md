# Quickstart: Administrator Role

How to check each pull request by hand on the local stack. Details are in
[contracts/rest-api.md](contracts/rest-api.md), [contracts/accounts-cli.md](contracts/accounts-cli.md)
and [contracts/ui-screens.md](contracts/ui-screens.md).

## Prerequisites

```bash
docker compose up -d --build --wait
A="docker compose exec api python -m febio_platform.app.accounts"
$A create --sign-in-name carla --display-name Carla
$A grant-admin --sign-in-name carla
$A create --sign-in-name emre --display-name Emre
$A list                                  # carla: administrator yes
```

## PR 1 — role, accounts, record

1. **Role (REQ-AD-002, 080)**: sign in as Carla → "Administration" is in the navigation. Sign in
   as another account → it is not, and `/administration/accounts` shows "Page not available".
2. **Create (REQ-AD-011, 020, 021, 085)**: create "dan" with a temporary password. In a second
   browser sign in as Dan → only the change-password page; `GET /api/v1/setups` answers 403 with
   `code: "password_change_required"`. Choose a new password → the start page.
3. **Same password refused (REQ-AD-022)**: as a user with a temporary password, enter the
   temporary password as the new one → refused.
4. **Reset (REQ-AD-012)**: set a temporary password for an account with an open session → the
   session ends; the old password no longer signs in.
5. **Expiry (REQ-AD-023)**: start the stack with `TEMPORARY_PASSWORD_VALID_DAYS=1`, set
   `temporary_password_set_at` two days back in the database → sign-in answers like a wrong
   password.
6. **Deactivate (REQ-AD-013, 005)**: make Emre an administrator, deactivate him → sessions end,
   the role is gone; reactivate → still no role.
7. **Last administrator (REQ-AD-004, 014)**: as the only administrator, "Deactivate" and
   "Remove administrator role" are disabled for the own row with the reason; the API answers
   409; `$A revoke-admin --sign-in-name carla` and `$A deactivate --sign-in-name carla` are
   refused. Make Emre an administrator and set a temporary password for him → still refused,
   until he has chosen his own password.
8. **Role taken back (REQ-AD-006, 088)**: with two administrators, remove the role of the one
   who has "Administration" open → the next action shows "Your administrator role was taken
   back."
9. **Record (REQ-AD-060, 065, 068)**: "Record" lists the administrator's actions of steps 2, 4,
   6, 7 and 8 with actor, action, target and outcome, the refused ones with their reason, and
   the commands of the prerequisites as "Server command". The two commands of step 7 are
   refused, change nothing and have no entry (REQ-AD-065 records changes). Steps 3 and 5 are
   not administrator actions and have no entry. Opening lists added no entries. No entry contains
   a password.

## PR 2 — ownership

1. **Overview (REQ-AD-033)**: deactivate an account that owns items → "Ownership" lists it with
   its numbers, and the items without an owner.
2. **Transfer (REQ-AD-030, 031)**: "Transfer…" → the dialog states the numbers, then moves them;
   the new owner can change the items; sharings stay.
3. **Single item (REQ-AD-086)**: as an administrator, "Transfer ownership…" in the menu of a
   setup of the deactivated account. A setup of an active owner does not offer it.
4. **Refusals (REQ-AD-032)**: a deactivated target, a predefined material and an item or account
   with an active owner (through the API) are refused with the reason, and nothing changes.
5. **No more rights (REQ-AD-050)**: as an administrator who is an outsider, renaming another
   user's setup is refused as for every outsider.

## PR 3 — groups

1. **Mark (REQ-AD-040)**: deactivate the only manager of a group → "No active manager".
2. **Name a manager (REQ-AD-041, 042)**: name an active member → they can manage the group. For a
   group with an active manager the action is not offered and the API answers 409.
3. **Sharing (REQ-AD-044, 045)**: share an item of a deactivated owner with a group and take it
   back; for an item of an active owner the API answers 409.
4. **Delete (REQ-AD-043)**: the dialog states how many setups and materials lose the sharing.

## Automated checks

```bash
cd backend
uv run pytest tests/unit tests/contract tests/architecture
uv run pytest -m integration tests/integration/test_administrator_role.py \
  tests/integration/test_admin_accounts.py tests/integration/test_temporary_password.py \
  tests/integration/test_administration_refused.py tests/integration/test_administration_record.py
cd ../frontend && npx ng test --watch=false && npx playwright test e2e/administration.spec.ts
```
