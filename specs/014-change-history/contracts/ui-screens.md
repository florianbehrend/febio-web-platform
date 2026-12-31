# UI Screens: History of Changes

Follows spec 002 (accessibility, themes) and spec 007 (design language). All words below are the
English texts of the screens.

## History panel (`features/shared/history-panel`) — PR A

Opened from the setup screen and, in PR B, from the material library: by the action "History" and
by the "last changed by …" line (REQ-CH-070). A side sheet with the heading "History of <item
name>".

Each entry (REQ-CH-071, REQ-CH-075):

- First line: relative time ("2 hours ago") with the full date and time as a title and for
  screen readers, the display name (with "(deactivated)" where it applies), "version 9".
- A mark where it applies: "by processing", "by an administrator". An entry made with a server
  command shows the mark and no name.
- One line per change: "<input>: <old> → <new>", read by screen readers as "<input>, was <old>,
  now <new>". An absent value reads "not set". Units as on the input screen.

Wording per kind:

| Kind | Text |
|------|------|
| `created` | "Created" |
| `duplicated`, `copied` | "Duplicated from <name>" / "Copied from <name>" |
| `changed` with `geometry.pending_file` | "Geometry file uploaded: <name>" / "Failed upload removed: <name>" |
| `changed` with `geometry.upload_taken_back` | "Upload of <name> taken back: its processing could not be started" |
| `changed` with `part.material_values` | "Material <name> of <part> updated to the current library values" |
| `changed` with `part.movement` or `part.force` | The vector as on the input screen: a direction and a size along an axis, otherwise its three components |
| `geometry_imported` | "Geometry: <old file> → <new file>", "<n> parts (before: <m>)", then "Removed: 2 material assignments, 1 contact" where it applies |
| `geometry_import_failed` | "Reading <name> failed" |
| `owner_transferred` | "Owner: <old> → <new>" |
| `shared`, `unshared` | "Shared with <group>" / "No longer shared with <group>" |
| `baseline` | "History starts here" |

States (REQ-CH-072, REQ-CH-073, REQ-CH-077):

- Loading: a progress indicator with the text "Loading history".
- Only the first entry (`created`, `duplicated`, `copied` or `baseline`): "No changes yet."
- More entries: a button "Show older changes"; after the last page "This is the oldest entry."
- Failure: "The history could not be loaded." with "Try again"; the item stays usable.
- A `field` code the frontend does not know is shown as the code (research R13).

Keyboard: the panel takes focus when opened, `Esc` closes it and returns focus to the control
that opened it; entries are a list that can be read item by item.

## Stale-version banner (spec 011, REQ-GR-075) — PR A

When the 412 answer has `changes_since > 0`, the banner gains the action "Show what changed"
(REQ-CH-074). It opens the history panel with only the entries after the version the screen
holds, under the heading "Changes since you opened this setup".
