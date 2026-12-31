# Contract: Screens (viewing results)

**Feature**: [spec.md](../spec.md) | **Plan**: [plan.md](../plan.md)

New frontend feature `frontend/src/app/features/results/`. All data comes from the operations
of [rest-api.md](rest-api.md) through the generated client (REQ-RS-100, ADR-009). Both themes,
keyboard, contrast and supported browsers as in spec 002; design language of spec 007
(REQ-RS-082).

## Routes

| Route | Screen | PR |
|-------|--------|----|
| `/setups/:setupId/runs/:runId/result` | Result screen | 2 |
| `/compare?runs=<runId>[:<partId>],…` | Comparison | 3 |
| `/setups/:setupId/runs/:runId/result/3d` | 3D view | 5 |

## Entry points

- Run list of spec 010 (REQ-RN-055, its PR 4): each run gets "Result" (link to the result
  screen) and a checkbox "Add to comparison" (PR 3). Until the run list is merged, the result
  screen is reached by its address.
- Comparison bar (PR 3): shown at the bottom of the workspace and of the setup list while runs
  are chosen; it lists them (setup name, start time), allows removing one, and offers
  "Compare" from two runs on. A fifth run is refused with "A comparison holds at most four
  runs." (REQ-RS-061). A run without an available curve cannot be chosen; its checkbox is
  disabled with the reason (REQ-RS-061). The choice is kept in local storage.

## Result screen (PR 2)

Top to bottom:

1. **Heading**: setup name and run start time; "The setup has changed since this run" where
   `setup_changed_since` (REQ-RS-042).
2. **Marks**: each mark as a chip with an icon and text, not colour alone; "Not validated"
   with its reason next to the key values (REQ-RS-040, REQ-RS-041).
3. **Model line**: the statement of REQ-RS-021 ("Force of the full ring, computed on a 5°
   sector." / "Full 3D model, not scaled.").
4. **Part choice**, only with several driven parts (REQ-RS-057).
5. **Key values**: finished: "Peak force", "Travel at peak", "Force at end" (two decimals,
   REQ-RS-033), plus "The force was still rising at the end of the travel." where
   `rising_at_end` (REQ-RS-031). Incomplete: "Highest force reached", "at travel",
   "Travel reached: 2.90 of 4.00 mm", and the run's reason (REQ-RS-032).
6. **Chart** (research R11), with "Show as table" beside it (REQ-RS-080).
7. **Actions**: "Compare" (adds the run to the comparison bar), "Export curve", "Export
   report" (from PR 4), "Read again" (only with `can_read_again`).

States (REQ-RS-053 to REQ-RS-055):

| API state | Screen |
|-----------|--------|
| `being_read` | "The result is being read." with a progress indicator; polls every 2 s and shows the result when it is there, without a reload. "Read again" with `can_read_again`, that is, while no reading was started for the run |
| `available` + `reading_again` | The result, with "Being read again." |
| `available` + `last_failure` | The result, with "The last reading failed on <date>: <reason>." |
| `not_available` | The reason, no chart, "Read again" for users who may change the setup |
| `no_result` | The reason ("A cancelled run has no result.", "No step of the movement converged: <run's reason>", "This run is older than result reading.") and "Read again" for `before_feature` |
| available, `no_curve_reason` | "This setup is driven by a force; there is no force–travel curve." |
| 404 | "This run no longer exists." |

## Chart (PR 2)

- Travel axis "Travel (mm)" from 0 to the largest total travel; force axis "Mounting force
  (N)" including zero (REQ-RS-051).
- Peak marked with a labelled marker on a finished curve.
- "Not computed" band from the travel reached to the total travel on an incomplete curve
  (REQ-RS-052), hatched and labelled, not colour alone.
- Keyboard: the chart is one tab stop; arrow keys move between points of the selected curve,
  Page Up/Down switch curve; the focused point shows "2.45 mm, 3.91 N" (REQ-RS-056).
- Text alternative, read by a screen reader on focus: "Mounting force of O-ring, run of
  20 Dec 2026 10:15. Peak force 3.91 N at 2.45 mm, force at end 0.63 N." or, incomplete,
  "Incomplete: travel reached 2.90 of 4.00 mm, highest force 3.12 N at 2.41 mm."
  (REQ-RS-081).
- Table view: columns "Travel (mm)" and "Mounting force (N)" (one pair per curve in a
  comparison), with a caption naming the runs (REQ-RS-080).
- Colours `--app-chart-1` … `--app-chart-4`, dash patterns and markers per curve (research
  R11, REQ-RS-062).

## Comparison (PR 3)

1. Chart with all shown curves; legend entries "O-ring 0.05 · 20 Dec 2026 10:15" with line
   sample, marker, and the marks "incomplete" / "not validated" as text (REQ-RS-062,
   REQ-RS-064).
2. Table of key values, one column per run, the reference first and labelled "Reference";
   rows with differences "+1.29 N (+33.2 %)"; where a pair has an incomplete run: "No
   difference: run 2 is incomplete." (REQ-RS-063, REQ-RS-064). "Make reference" on every
   other run rewrites the address with that run first.
3. "What differs": one line per difference, e.g. "Friction of the contact Seating – O-ring:
   0.01 and 0.05"; or "The runs use different geometries; only the model and the settings are
   compared." (REQ-RS-065).
4. Notes for runs that are `gone` ("One run no longer exists.") or `no_curve` ("Run of
   20 Dec 2026 10:15: the result is being read."), and "A comparison needs two runs." when
   one curve is left (REQ-RS-067).
5. Part choice per run where a run has several driven parts; choosing for one run chooses the
   paired part for the others (REQ-RS-069).
6. Actions: "Export comparison", "Copy link".

## 3D view (PR 5)

The viewer of spec 003 (ADR-008) showing the deformed sector or model; a travel slider that
snaps to stored states and says "State at 2.40 mm"; field choice "Contact pressure" / "Von
Mises stress"; a scale with unit MPa and min / max as text, in a palette readable without
red–green (REQ-RS-090 to REQ-RS-095).

## Tests

- Vitest: chart scales and ticks, the not-computed band, keyboard navigation, text
  alternative, state handling of the result screen, comparison table texts, the comparison
  bar's limit.
- Playwright with the API stubbed, axe in both themes with 0 violations (SC-006): result
  screen (finished, incomplete, being read, not available, no result), comparison of the two
  reference runs, keyboard-only use.
