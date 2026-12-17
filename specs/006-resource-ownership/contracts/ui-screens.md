# Screens: Resource Ownership

**Feature**: [../spec.md](../spec.md) | **Plan**: [../plan.md](../plan.md) |
Requirements: REQ-OW-030 to REQ-OW-036

Changes to the screens of spec 003
([../../003-simulation-input-setup/contracts/ui-screens.md](../../003-simulation-input-setup/contracts/ui-screens.md)).
No new route. Controls are Angular Material components (REQ-FE-011); WCAG AA in both themes
(spec 002).

The screens know which items are the user's own only from `may_change`, and which items have
no owner only from `owner_display_name === null` (REQ-OW-035). They never see an account ID.

## Shared pieces

- **Owner label** (`features/shared/owner-label`, new): shows the display name, "no owner" or,
  for a predefined material, nothing (the "predefined" label stays).
- **"Show everyone's" switch**: `mat-slide-toggle`, off when the page opens. Off shows the
  items with `may_change || owner_display_name === null`. Predefined materials have no
  owner, so they are included. On shows every item.
- **Own-items filter** (`features/shared/own-items.ts`, new): a pure function
  `visibleItems(items, showEveryone)`, unit-tested on its own.

## Setup list (`/setups`) — PR 1

| Element | Behaviour | Requirement |
|---|---|---|
| "Owner" column | Owner label of each setup | REQ-OW-032 |
| "Show everyone's" switch | In the header next to "New setup" | REQ-OW-035 |
| Row actions | `may_change`: rename, duplicate, delete. Otherwise: duplicate only. The name link opens the setup in both cases | REQ-OW-032 |
| Empty own list (switch off, no item with `may_change`) | Text: "You have no setups of your own yet. Create one with "New setup", or turn on "Show everyone's" to see your colleagues' setups and duplicate one." Shown above any rows without an owner | REQ-OW-036 |
| 403 on rename or delete | Rename: the Problem `detail` is shown in the rename dialog, at the place of the action. Delete: in the page message (`role="alert"`). In both cases the list reloads | REQ-OW-034 |

## Setup workspace (`/setups/:id`) — PR 1

| Element | Behaviour | Requirement |
|---|---|---|
| Read-only banner | Shown when `may_change` is false, above the steps: "This setup belongs to {owner}." or "This setup has no owner.", then "You can look at everything. To change it, duplicate it." and a "Duplicate" button that duplicates and opens the copy | REQ-OW-033 |
| Inputs of every step | `disabled` while `SetupStore.readOnly()`; actions that change (upload, replace, dismiss, remove, add contact, take over library values) are hidden; navigation, part selection and the 3D view keep working | REQ-OW-033 |
| 403 on any change | The message appears at the place of the action, as for other errors. The store reloads the setup, so the banner appears and the inputs become read-only | REQ-OW-034, edge case "Ownership moves while a user is editing" |

`SetupStore` gains `readonly readOnly = computed(() => this.detail()?.may_change !== true)`.
Steps read it; they do not compute ownership themselves.

## Material library (`/materials`) — PR 2

| Element | Behaviour | Requirement |
|---|---|---|
| Owner label | Next to the name, beside the existing "predefined" and hardness labels | REQ-OW-030 |
| "Show everyone's" switch | In the header next to "New material" | REQ-OW-035 |
| Row actions | `may_change`: edit, copy, delete. Otherwise: copy only | REQ-OW-031 |
| Empty own list | "You have no materials of your own yet. Create one with "New material", copy one, or turn on "Show everyone's"." The predefined materials stay listed below | REQ-OW-036 |
| 403 on save or delete | The message in the dialog or page message; the library reloads | REQ-OW-034 |
| 409 "name already used" on save, the name belongs to a material of another user (`!may_change`, `owner_display_name !== null`; names compared without case) | In the dialog, instead of the Problem `detail`. Switch off: "This name is used by a material of <display name>. Turn on "Show everyone's" to see it, or choose a different name." Switch on: "This name is used by a material of <display name>. Choose a different name." Any other name clash keeps the `detail` | REQ-OW-037 |
| The same 409, action under the message | Button "Discard and show it". It closes the dialog without saving, turns "Show everyone's" on if it is off, and focuses the row of that material (`aria-current="true"`, marked by its background) until the switch changes or another action of the library starts. No such button for any other name clash | REQ-OW-038 |

## Material choice for a part (materials step) — PR 2

The selection list gets the same filter and switch (REQ-OW-035). Choosing any material,
whoever owns it, stays allowed (REQ-OW-012).

## Tests

- Vitest: `visibleItems`; owner label; list and library actions for `may_change` true and
  false; empty-own text; banner; inputs disabled when read-only; 403 reloads and shows the
  message.
- Playwright (`frontend/e2e/ownership.spec.ts`, API stubbed with `page.route`): Bert's view
  of Anna's setup (switch, read-only workspace, duplicate opens an editable copy), with an axe
  check in both themes.
