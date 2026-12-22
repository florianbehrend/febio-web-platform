# Contract: Input Screens

**Requirements**: REQ-SI-024 to REQ-SI-027, REQ-SI-086, REQ-SI-087, REQ-SI-091 to REQ-SI-095,
REQ-SI-097 to REQ-SI-103

All screens follow the styling contract of spec 002
([design-tokens.md](../../002-frontend-foundation/contracts/design-tokens.md)): Angular
Material components first, colours only from theme tokens, spacing from `--app-space-*`.

## Routes

| Route | Screen | Notes |
|-------|--------|-------|
| `/` | — | Redirects to `/setups`. |
| `/setups` | Setup list | Create, open, rename, duplicate, delete. Shows name, part count, ready state, last change. "Duplicate" creates the copy at once, named by the API ("<name> copy", then "<name> copy 2" …), and opens it; the name is changed in the workspace header. The same pattern as "copy" in the material library (REQ-SI-006). |
| `/setups/:setupId` | — | Redirects to the `geometry` step. |
| `/setups/:setupId/:step` | Setup workspace | `step` ∈ `geometry`, `materials`, `loads`, `interactions`, `mesh`, `readiness`. Unknown step → not-found view. |
| `/materials` | Material library | List, create, edit, copy, delete. |
| `/theme-demo` | Theme demo (temporary, from spec 002) | Moved from `/`. |

Every route is deep-linkable and survives a reload (REQ-FE-010, REQ-SI-094). The header
gains two links: "Setups" and "Materials".

## Setup workspace layout

```text
┌ header: app title · Setups · Materials ·············· theme toggle ┐
├ Setups › setup name (editable) ·············· readiness chip ───────┤
├ steps: 1 Geometry  2 Materials  3 Loads  4 Interactions  5 Mesh  6 Readiness ┤
├───────────────────────────────┬────────────────────────────────────┤
│ step panel (forms, lists)     │ 3D preview (shared by all steps)   │
│ + part list                   │ axes indicator · reset view        │
│ ← Back: …        Next: … →    │                                    │
└───────────────────────────────┴────────────────────────────────────┘
```

- "Setups" before the setup name is a link to `/setups`, in a `nav` labelled "Breadcrumb"
  (REQ-SI-100).
- The step footer is the last thing in the step panel, in a `nav` labelled "Previous and
  next step". It holds "Back: <step>" and "Next: <step>" (REQ-SI-097). Geometry has no
  "Back", Readiness no "Next". The footer sticks to the bottom edge of the window while
  the panel is longer than the window (REQ-SI-098).
- Without a geometry, "Next: Materials" is shown as an unavailable link (`role="link"`,
  `aria-disabled="true"`) and is described by "Upload a geometry first." (REQ-SI-099). The
  steps of the step bar that are not available yet use the same markup.
- After "Back" or "Next" the focus is on the `h2` of the opened step (REQ-SI-103). The
  step bar keeps `aria-current="step"`. A step opened in the step bar leaves the focus on
  its link. Only a completed navigation started by "Back" or "Next" moves the focus: one
  that is cancelled, or opened in a new tab, leaves it where it is.
- "Back", "Next" and the main action of the Readiness step show an outline when they have
  the keyboard focus, like the links around them (REQ-SI-095).

- The part list and the 3D preview stay visible in every step, so a part can always be
  identified. Below 960 px width the preview moves above the panel.
- The readiness chip shows "Ready" or "n to fix"; selecting it opens the Readiness step.
- Steps 2 to 6 are disabled until `geometry` is not null (REQ-SI-027, REQ-SI-093). After
  that the user moves freely between steps.

## Selection contract (part list ↔ 3D preview)

One signal-based store per open setup holds `selectedPartId: string | null`.

| Action | Result |
|--------|--------|
| Select a row in the part list (click, or Enter/Space on the focused row) | `selectedPartId` set; the viewer highlights the mesh whose node name equals the part's `body_id` (REQ-SI-025). |
| Click a part in the preview | `selectedPartId` set; the list row is marked selected and scrolled into view. |
| Click empty space in the preview, or press Escape | Selection cleared. |

The viewer host element exposes `data-selected-body="<body_id or empty>"` and
`data-loaded="true|false"` so end-to-end tests can assert state without reading pixels.
The part list is the keyboard alternative to picking in the preview (REQ-SI-095); the
preview canvas has `role="img"` and a label listing the part names.

## Step behaviour

| Step | Content | Saving |
|------|---------|--------|
| Geometry | File picker and drop zone (accepts `.stp,.step,.igs,.iges`); file name, format, upload time; import state: "processing" with a progress indicator, or "failed" with the file name, the reason, "upload again" and "Dismiss" (REQ-SI-105); the failure is an error only while the setup has no geometry, otherwise a neutral note saying that the previous geometry is still in use (REQ-SI-104); "Sending the file…" only while a file is being sent, so that renaming a part does not move the page (REQ-SI-107); part list with rename. Replacing an existing geometry asks for confirmation first and then sends `replace=true`. | Upload on file choice. Rename on blur or Enter. |
| Materials | Per part: assigned material (name, model, values with units) or "none"; a select with the library; link to the library; note and "update to library version" when `library_state` is `changed`; note when `deleted`. | On selection. |
| Loads | Per part: fixation (three checkboxes x, y, z), movement and force (toggle "axis + distance" / "components"; units shown). Parts with a fixation or movement show the chip "held stiff" with an explanation tooltip (REQ-SI-057). | On blur or Enter per field group, after client-side checks. |
| Interactions | List of contacts (part A, part B, friction); "add contact" with two part selects that exclude the same part and existing pairs; warning text above 1. | On add; friction on blur or Enter. |
| Mesh | Per part: maximum mesh size in mm, with the default pre-filled and the range allowed, from 0.01 mm to the part's largest dimension ("0.01 to … mm"). A part smaller than 0.01 mm shows "Smaller than 0.01 mm, so it keeps 0.01 mm", and its field is read-only; the readiness report warns about it (REQ-SI-073). | On blur or Enter, after client-side checks. |
| Readiness | "Ready for simulation" or "Not ready for simulation: n to fix", then the findings grouped by severity: "To fix" (blocking) and "Worth a second look" (warnings, also shown for a ready setup). Each finding is a link that names its step; selecting it navigates to `finding.step` and selects `finding.part_id`, or marks the contact `finding.contact_id` in the Interactions step (REQ-SI-087). One main action below the verdict: "Back to setups" when ready (REQ-SI-101), otherwise "Fix: <step of the first blocking finding>", which does what selecting that finding does (REQ-SI-102). | — |

## Material library screen

- Table: name, model, density, key parameters, labels "predefined" and "estimated from
  hardness (50 Shore A)".
- Create/edit dialog: name, model select, density, the model's parameters with units
  (REQ-SI-040). With model Neo-Hooke, the toggle "from Shore A hardness" shows a hardness
  field; on a valid value the dialog calls the estimate endpoint and fills C10 and bulk
  modulus, which stay editable (REQ-SI-041).
- After a refused save the dialog scrolls to what explains it: the form-level error with
  its action "Discard and show it", or else the first field with a message (REQ-SI-109).
  The form can be taller than the dialog, at 375×667 and at 1366×768 alike.
- Predefined rows offer only "copy" (REQ-SI-037).
- Warnings (REQ-SI-108): a row shows each entry of the material's `warnings` under its
  parameters, with a warning icon. The dialog shows the same sentences above its buttons
  while the entered Yeoh values meet a condition, in a live region (`role="status"`), and
  still saves. The dialog works them out itself from the two rules of data-model.md; the
  sentences are the ones the API returns.

## Errors, loading and empty states

| Situation | Behaviour |
|-----------|-----------|
| 422 from the API | Each `errors[].field` message is shown under the matching form field; unmatched messages go to a form-level error (REQ-SI-092). |
| 409, 413, 415 | The Problem `detail` is shown at the place of the action (upload zone, form). |
| Network error or 5xx | The message "Could not save. Try again." at the place of the action. The field keeps the user's value. |
| Geometry `processing` | The workspace polls `GET /setups/{id}` once per second; other steps stay disabled; leaving and returning resumes polling. |
| No setups / no contacts / no user materials | An empty-state text with the primary action. |
| Setup not found | The app's not-found view. |

Client-side checks repeat only what the API also enforces (required, numeric, ranges); the
API stays the authority.

## Data access

A single `ApiClient` layer in `frontend/src/app/core/api/` wraps `HttpClient` and uses the
types generated from `backend/openapi.json` (research R10, ADR-009). Components never build
URLs themselves. All requests go to same-origin `/api/v1/…`.
