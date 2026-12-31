# UI Screens: Administrator Role

Follows spec 002 (accessibility, themes) and spec 007 (design language). Texts are the English
texts of the screens.

## Navigation and guards — PR 1

- "Administration" in the main navigation only while `is_administrator` is true (REQ-AD-080).
- Routes `/administration/accounts`, `/ownership`, `/groups`, `/record`; `/administration`
  redirects to `accounts` (REQ-AD-081). For other users the routes show "Page not available".
  Opening a route reads the session again, so a role given during the session counts at once
  (REQ-AD-006). If the session cannot be read for another reason than 401 (network error, 5xx),
  the route opens and the backend decides with its 403 (REQ-AD-007).
- While `must_change_password` is true, every route shows the change-password page with the
  note "Your password was set by an administrator. Choose your own password to continue." and
  the sign-out control; after the change the remembered page (REQ-AD-085).
- A 403 with `code: "not_administrator"` inside Administration shows "Your administrator role
  was taken back." and the start page (REQ-AD-088). Other 403 answers stay with the screen.

## Accounts — PR 1 (REQ-AD-082 to REQ-AD-084)

Table: display name, sign-in name, state (active / deactivated), administrator, "must change
password", created, last sign-in. Actions per row in a menu: "Set temporary password",
"Deactivate" / "Reactivate", "Make administrator" / "Remove administrator role". Actions that
REQ-AD-004 or REQ-AD-014 refuse are disabled with the reason as a description ("This is your
own account." / "The platform needs at least one active administrator."). "Make administrator"
is disabled for a deactivated account: "A deactivated account cannot be an administrator.
Reactivate it first." (REQ-AD-003).

- "Create account": sign-in name, display name, temporary password, with the password rules
  below the field. On success: "Account created. Tell <name> the temporary password; they must
  change it by <date>." The date is `temporary_password_expires_at` of the answer, so it follows
  the configured period (REQ-AD-023).
- Password fields hide the input and offer "Show"; the value is cleared when the dialog closes
  and is never shown again.
- Confirmations: "Deactivate <name>? Their sessions end and they can no longer sign in." (adds
  "Their administrator role is removed." where it applies); "Remove the administrator role from
  <name>?"

## Ownership — PR 2 (REQ-AD-086)

- "Items without an active owner": one row per deactivated owner with the numbers of setups and
  materials, one row "No owner"; each with "Transfer…". If the list cannot be loaded, also on a
  reload after a transfer, the table is not shown: "The items could not be loaded." and "Try
  again", so no row offers a transfer from numbers that are out of date.
- Transfer dialog: what to transfer (all / only setups / only materials), new owner (active
  accounts by display name and sign-in name). "Continue" shows "4 setups and 2 materials will
  get the owner Anna." and "Transfer"; afterwards "Transferred 4 setups and 2 materials."
  If the accounts cannot be loaded: "The accounts could not be loaded." with "Try again";
  "Continue" keeps that message instead of asking to choose an owner that cannot be chosen.
- Setup screen and material library: for an administrator the menu of an item whose owner is
  deactivated or missing has "Transfer ownership…", which opens the same dialog for that one
  item. Items of active owners do not offer it (`owner_is_active`, REQ-AD-036). The list of new
  owners leaves out the administrator's own account (REQ-AD-035).

## Groups — PR 3 (REQ-AD-087)

- Table of all groups: name, members, managers, mark "No active manager".
- "Name a manager…" only for marked groups: choose an active member.
- "Delete group…": "3 setups and 1 material will no longer be shared with <group>."
- For an item whose owner is deactivated, the "Share" dialog of spec 011 is available to an
  administrator, with the note "The owner is deactivated. You act as an administrator." It does
  not offer the groups of which the administrator is a member (REQ-AD-046).

## Record — PR 1 (REQ-AD-062)

Table, newest first: time, who ("Server command" where no person), action in words, what it
applied to, outcome ("Done" / "Refused: <reason in words>"). "Show older entries" loads the next
page. Empty: "No administrator actions yet."

## Accessibility

Tables have captions and header cells; row actions are reachable by keyboard; dialogs trap
focus and return it; states are not shown by colour alone; every screen passes axe in both
themes (REQ-AD-089).
