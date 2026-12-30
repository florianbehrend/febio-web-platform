# Contract: Screens (running a simulation)

**Feature**: [spec.md](../spec.md) | **Plan**: [plan.md](../plan.md)

Controls come from Angular Material or our own components (REQ-FE-011, REQ-FE-020); the
design language of spec 007 applies.

## Run step in the setup workspace

A new step **Run** after the Mesh step (spec 009) in the Back/Next flow (REQ-SI-097).

- **Start area** (owner only): a "Check and start" button. Disabled with the reason and a link
  when the setup is not ready or the mesh is not ready (REQ-RN-020). Pressing it starts the
  check and shows "Checking the setup…" until it is done.
- **Start dialog** (REQ-RN-022): lists readiness warnings, the full 3D warning (REQ-RN-023)
  and each sharp corner with its part and the sentence "The lead-in of this part may be too
  small; the run will round its sharp corners and is not validated." (REQ-RN-021). A refusal from the check replaces the
  start button with the reason, including the refusal of a full 3D mesh while full 3D runs are
  switched off (REQ-RN-016). Buttons: "Start run" and "Cancel". Focus starts on the first
  warning.
- **Run list** (REQ-RN-055): one row per run, newest first: state chip, start time, duration,
  model ("3° sector" or "full 3D"), marks as chips with their text on focus and hover, "setup
  changed since" note, size of its files, links to the run started from it or from which it
  was started.
- **Note on held-stiff parts** (REQ-RN-067): where the setup has held-stiff parts, a short
  note says that their mesh size has no effect on the run.
- **Run detail** (row expands):
  - waiting: "Waiting for a free worker" (REQ-RN-052);
  - running / retrying: a determinate progress bar "2.1 of 4.0 mm" (REQ-RN-053), "Cancel run";
  - finished: settings, marks, largest penetration, output files to download; log excerpt
    behind "Show solver log" (REQ-RN-054);
  - incomplete / failed: travel reached, reason, log excerpt shown, and two buttons:
    "Change settings and run again" and "Leave as it is" (REQ-RN-043);
  - "Delete run" for runs that are not active, with a confirmation (REQ-RN-036).
- **Change settings form** (REQ-RN-044): three number fields with units, limits and one-line
  explanations:
  - Corner rounding radius (mm): "Rounds sharp edges of stiff parts that the seal slides over."
  - Contact stiffness (penalty): "Lower values let the seal slip into stiff parts a little and
    help the solver finish."
  - Largest step (mm of travel): "Smaller steps take longer but help when the run stops at
    the same place."
  Filled in with the last attempt's values; out-of-range values show the limit.
- Read-only viewers (spec 006) see the run list and details, no buttons.

## Accessibility

Every action by keyboard; state changes announced through a polite live region; progress bar
with an accessible name and value text; axe checks in the end-to-end tests (spec 002).
