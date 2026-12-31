# Screens: Groups and Shared Editing

All screens follow spec 002 (accessibility, keyboard, theme, supported browsers, REQ-FE-019,
REQ-FE-020) and the design language of spec 007 (REQ-GR-082). Texts below are the English
wording; the tests use them.

## Version conflict (PR 1, REQ-GR-074, REQ-GR-075)

- The setup workspace header and the material library row show "Last changed by Bert, 14:02"
  (date when not today; "Last changed: unknown" when null).
- Saves of one item go one after the other, each with the version of the previous answer
  (REQ-GR-083); a 412 discards the queued saves.
- On 412, the first sentence depends on the body: another account → "Bert changed this setup at
  14:02."; the user's own processing → "The geometry you uploaded has been imported."; the user by
  a request → "You changed this setup in another tab or window at 14:02."
- On 412: an inline banner at the place of the action, role `alert`:
  "Bert changed this setup at 14:02. Your change was not saved." The typed values stay visible
  and editable for copying. One action: **Discard my changes and reload**. Focus moves to the
  banner.
- On 428 (only from a broken client): the generic error message.

## Setup list and material library (PR 2 setups, PR 3 materials)

- "Show everyone's" off: items with `may_change`, items without an owner, predefined materials
  (REQ-GR-070, research R8).
- A shared item's row: owner label as today, plus "Shared with: O-ring team, Materials team"
  (REQ-GR-071).
- Actions: Open/Edit and Rename when `may_change`; Delete when `may_delete`; **Share** when
  `may_share`; Copy/Duplicate always (REQ-GR-072).

## Share dialog (REQ-GR-073)

Title "Share “O-ring demo”". One checkbox per group the user is in, checked when shared.
Groups the item is shared with but the user has left: checked, with "(you left this group)";
unchecking removes it, and it then disappears. No groups at all: "You are not in any group yet."
with a link **Create a group** to the groups screen. **Save** applies the differences
(`shareSetup` / `unshareSetup` per group); **Cancel** discards.

## Groups screen (`/groups`, REQ-GR-077)

Navigation entry **Groups**. Two sections: **My groups** and **Other groups**, each row with the
name and "N members". Button **Create group** (dialog with name field, REQ-GR-002/003 errors
inline).

## Group page (`/groups/:groupId`, REQ-GR-078 … REQ-GR-081)

- Heading with the group name; managers see **Rename** and **Delete group**.
- **Members**: display names; "Manager" badge; "Deactivated" badge. Managers see per row
  **Make manager** / **Remove as manager** and **Remove from group**; **Add member** opens a
  searchable list of active accounts not yet in the group (`listAccounts`).
- **Leave group** for every member; refused with the message of REQ-GR-007 for the last manager.
- **Shared with this group**: two lists, Setups and Materials, with owner; managers and owners see
  **Stop sharing** per item.
- **Share with this group** (members): dialog with tabs **Setups** and **Materials**, only the
  user's own items not yet shared with this group, a name search, checkboxes, **Share selected**.
  Empty: "You own no setups or materials yet."
- **Leave group** asks first, because only a manager can add the user again.
- PR 2 has only setups on this page and in its dialogs; the materials and the tabs come with PR 3.
- **Delete group** confirmation: "Delete “O-ring team”? 3 setups and 1 material will no longer be
  shared with it. The items themselves are not deleted."

## Losing access (REQ-GR-076)

A 403 on a change in the workspace shows the message at the action and reloads the setup, which
then renders read-only as in REQ-OW-033.
