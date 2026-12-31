# Feature Specification: Viewing Results

**Feature Branch**: `012-results-viewing`

**Created**: 2026-12-20

**Status**: Draft

**Input**: User description: "Issue #46: viewing the results of a simulation run. Read the
solver output a run kept, show the mounting force over the travel of the moved part with its key
values, compare runs in one chart, export the curve and a short report, and, as a stretch goal,
show the deformed mesh with a result field. Slices: #107 (read the output and serve the curve),
#108 (chart, comparison, CSV export), #109 (3D view and report). Builds on spec 010 (simulation
run), spec 008 (solver runtime) and ADR-014 (sector model)."

## Clarifications

### Session 2026-12-20 (decisions taken while specifying, issue 46)

These were decided from the issue, the simulation specification (spec 010) and ADR-014. A
reviewer may change any of them before approval.

- Q: Which force is "the mounting force"? → A: The force that has to be applied to a part
  with a prescribed movement to move it: the component, along the direction of the movement,
  of the reaction force the solver reports on that part (REQ-RN-066). It is positive when the
  part has to be pushed in the direction of the movement and negative when the seal pulls the
  part along. It is plotted over the travel: the distance that part has moved since the
  movement began.
- Q: A sector model computes a slice of the ring. Which force is shown? → A: Always the force
  of the full ring. This feature multiplies the force the solver reports by 360° divided by
  the sector angle, once, and says so with every result. A full 3D run is not scaled.
- Q: The model first fits and seats the seal, then moves the part (REQ-RN-009). Does the curve
  include the fitting? → A: No. The curve starts where the prescribed movement starts, at
  travel 0. The force there may already be different from zero. The point at travel 0 is the
  last converged step of the fitting and seating (REQ-RS-003).
- Q: Does an incomplete run have a result? → A: Yes, the curve up to the travel reached, marked
  incomplete on the chart, in the exports and in the comparison. Its highest force is called
  "highest force reached", never "peak force" (REQ-RN-047).
- Q: Which runs can be compared? → A: Any two to four runs the user may see, of the same setup
  or of different setups, because design variants are usually duplicated setups.
- Q: What does the comparison say besides the curves? → A: The key values side by side, the
  difference of each run to the reference run (the first one chosen), the marks of each run
  and the inputs in which the runs differ (for the reference case: the friction of the
  contacts).
- Q: Are values between the solver's steps estimated? → A: No. The curve consists of the
  solver's converged steps. Nothing is smoothed or fitted. The peak is the largest of these
  values.
- Q: When are results read? → A: Once, after the last attempt of a run has ended, outside a
  web request. The result is stored with the run. A cancelled run has no result, even where
  it kept output for part of the travel: the user stopped it, so nothing is read.
- Q: Who may see results and exports? → A: Every signed-in user who may see the run (spec 010,
  spec 006). Only users who may change the setup may ask to read a result again.
- Q: Which format has the report? → A: One self-contained page that opens in a browser without
  the platform and can be printed. A PDF export is out of scope.
- Q: How is a sector result shown in 3D? → A: As computed: the sector, not a revolved ring.
- Q: What about a setup driven by a force instead of a prescribed movement? → A: It has no
  travel defined in advance. Such a run has a result without a force–travel curve and without
  key values; the result says so (REQ-RS-024). Its 3D view, where delivered, works as for
  other runs.

### Session 2026-12-20 (clarification with the author of the specification)

- Q: Is the 3D view of the deformed mesh part of this specification or a later one? → A: It
  stays here as a stretch goal (user story 6, P3). It may be left out of the first release;
  the curve, the comparison and the exports do not depend on it.
- Q: Does the comparison cover runs of different setups, or only runs of one setup? → A: Both,
  from the first release (REQ-RS-060, REQ-RS-068). A design variant is usually a duplicated
  setup, so a comparison within one setup would miss the main use.
- Q: Is the curve shown while the run is still running? → A: No. A result exists only after
  the last attempt has ended (REQ-RS-001). While a run is running, the progress of spec 010
  (REQ-RN-053) is all the user sees.
- Q: Does the report belong to the first release, with the export of the curve? → A: The
  export of the curve is P2. The report is P3 (user story 7) and may be left out of the first
  release, like the 3D view.
- Q: Where is the tolerance against the project partner's values stated, and is meeting it a
  condition of this feature? → A: It is stated here (REQ-RS-111), as the criterion of the
  validation test of issue #76. This feature is responsible for reading an output correctly
  (REQ-RS-110); whether a run of the reference case agrees with the reference depends on the
  model of spec 010 and is not a condition for delivering this feature.

### Session 2026-12-28 (after the reviews of pull request 141)

- Q: When does a run get a result? → A: When its last attempt was not cancelled and has at
  least one converged step of the second step of REQ-RN-009, whether the setup is driven by a
  movement or by a force (REQ-RS-001). A run driven by a force gets a result without a curve.
- Q: Which states does a result have? → A: Four: "being read", "available", "not available"
  (the reading failed) and "no result" (nothing is read, with the reason), so that the
  interface has an answer for every run (REQ-RS-002).
- Q: When is the result of a run from before this feature read? → A: Not when it is opened:
  opening is allowed for every viewer and must not write. Such a run has "no result" until a
  user who may change the setup uses "Read again" (REQ-RS-009).
- Q: How are parts and contacts of different setups paired in a comparison? → A: By the body
  of the geometry a part stands for, where the snapshots refer to the same stored geometry: a
  duplicated setup keeps the geometry of its source (REQ-SI-006), so its parts pair with the
  parts of the source whatever they are named. A contact pairs with the contact between the
  paired parts. Where the snapshots refer to different stored geometries, also after a new
  upload of the same file, nothing is paired (REQ-RS-065).
- Q: Which run is "the first" in a comparison? → A: The reference run: the first one the user
  chose, which is the first in the comparison's address. The user can make another run the
  reference (REQ-RS-063).

### Session 2026-12-31 (review of the plan, pull request 180)

- Q: May a user start the reading of a run that has ended but for which no reading was started,
  because the start was lost? → A: Yes, with "Read again", as long as no reading is in progress
  (REQ-RS-009). The platform also finds such a run by itself.
- Q: The run's metadata say that a step of the movement converged, but the output has none. Is
  the result "not available" or "no result"? → A: "No result", as for every run without such a
  step (REQ-RS-055); reading again would not change it.
- Q: Is the force of a sector run scaled whatever the direction of the movement? → A: A sector
  run moves along its axis, or at most 1° off it: spec 009 refuses a sector mesh for a
  movement or force further off the axis (REQ-ME-013). The scaling of REQ-RS-021 applies to
  the component of the force along the axis only (session 2026-12-29).

### Session 2026-12-29 (after the second review of pull request 141)

- Q: Which component of a sector's force is scaled, and along what is its travel measured? →
  A: The mounting force of a sector run is the component of the reaction force along the
  axis of the sector, times the force scale factor; the parts across the axis cancel over
  the full ring and are not part of it. The travel stays the travel along the movement that
  spec 010 reports (REQ-RN-066), so that it runs to the total travel the user entered; it
  differs from the travel along the axis by at most 0.015 % (1 − cos 1°) (REQ-RS-021).
- Q: When exactly is a result read? → A: When the run reaches a final state (finished,
  incomplete or failed, REQ-RN-031) and neither the retry of REQ-RN-040 nor the repeated
  attempt of REQ-RN-048 is pending. A run gets no further attempt after that: running again
  with changed settings is a new run with its own result (REQ-RN-045) (REQ-RS-001).
- Q: What does a user see while an available result is read again, and if that reading fails?
  → A: The earlier result, which stays "available", with the note that it is being read
  again. A reading that fails leaves the earlier result in place and reports the failure
  with it (REQ-RS-009).
- Q: What does a comparison opened from an address do with a run that has no curve? → A: It
  shows the other runs and names that run with its state. Only choosing runs in the user
  interface is refused for such a run (REQ-RS-061, REQ-RS-067).
- Q: How do differences work with more than two runs, some incomplete? → A: The rule holds
  for each pair of a run and the reference run: where either of the two is incomplete, their
  values stand side by side and no difference is stated (REQ-RS-064).
- Q: How many digits do the programming interface and the exports give? → A: The stored
  values without rounding, so that a test through the interface can check the 1e-9 of
  REQ-RS-110 (REQ-RS-033).

## User Scenarios & Testing *(mandatory)*

The users are the product designers at the project partner ("user" below). They are not
simulation experts: they want to know how much force it takes to mount the seal and how a
design change alters that. Clients other than the screens are users too: scripts, and later
agents acting for a signed-in user.

The examples use the reference case of spec 003: an O-ring between a seating and a housing
that moves 4.0 mm, run once with a friction of 0.01 and once with 0.05.

### User Story 1 - See the mounting force of a run (Priority: P1)

Anna's run of the O-ring setup has finished. She opens it and sees one curve: the mounting
force over the travel of the housing, from 0 to 4.0 mm. Above the curve she reads three
numbers: the peak force, the travel at which it occurs, and the force at the end. A line below
tells her that the run used a 5° sector and that the force is that of the full ring.

**Why this priority**: The force curve is what a designer runs the simulation for. Without
it, a finished run is a set of files nobody on the team can read.

**Independent Test**: Give the feature the stored output of a finished run whose values are
known. Ask for the result of that run and check the curve point by point and the three key
values. Open the run in the workspace and see the same curve and numbers.

**Acceptance Scenarios**:

1. **Given** a finished run of a setup in which the housing moves 4.0 mm, **When** the user
   opens the run's result, **Then** they see the mounting force in N over the travel in mm
   from 0 to 4.0 mm, the peak force, the travel at the peak and the force at 4.0 mm.
2. **Given** a run on a sector of 5°, **When** its result is shown, **Then** every force is
   72 times the force the solver reported for the sector, and the result says "force of the
   full ring, computed on a 5° sector".
3. **Given** a run that has just ended, **When** the user opens it before the result has been
   read, **Then** the screen says that the result is being read and shows it without a reload
   once it is there.
4. **Given** a finished run, **When** a client asks the programming interface for its
   result, **Then** it gets the same points, key values, units and marks as the screen shows.
5. **Given** a run whose result is marked "settings changed, not validated" (REQ-RN-042),
   **When** its result is shown, **Then** that mark and the changes it names stand next to the
   key values, not only in the run list.
6. **Given** the same stored output, **When** the result is read twice, **Then** both results
   are identical.

---

### User Story 2 - Understand a run that did not reach the end (Priority: P1)

Bert's run stopped at 2.9 mm of 4.0 mm. He still wants to see what the seal did up to there.
The chart shows the curve up to 2.9 mm, the rest of the axis stays empty and is labelled "not
computed". The key values say "highest force reached" and "travel reached", and the reason
from the run stands next to them. A run that never converged shows no curve, only why.

**Why this priority**: Spec 010 promises a partial result for runs that end early
(REQ-RN-043, REQ-RN-047). Showing it as if it were complete would mislead a designer into
reading a peak that may not be the peak.

**Independent Test**: Give the feature the output of a run that ended at a known travel.
Check that the curve ends there, that no value is called "peak force", and that the screens,
both exports and the comparison all carry the mark "incomplete".

**Acceptance Scenarios**:

1. **Given** an incomplete run that reached 2.9 mm of 4.0 mm, **When** its result is shown,
   **Then** the curve ends at 2.9 mm, the axis runs to 4.0 mm, and the range from 2.9 to
   4.0 mm is labelled as not computed.
2. **Given** the same run, **When** its key values are shown or exported, **Then** they are
   "highest force reached", the travel at that force and "travel reached: 2.9 of 4.0 mm", and
   no value is called "peak force" or "force at the end".
3. **Given** a run in which no step of the second step of REQ-RN-009 converged (also one that
   converged only while fitting and seating the seal), **When** the user opens its result,
   **Then** the screen says that there is no result and shows the run's reason, and no chart.
4. **Given** a run whose output cannot be read (a file is missing, cut off or not what the
   solver writes), **When** the result is read, **Then** the result is "not available" with a
   plain reason, the run itself is unchanged, and a user who may change the setup can ask to
   read it again.
5. **Given** a cancelled run, also one that was cancelled after part of the travel, **When**
   the user opens it, **Then** the screen says that a cancelled run has no result.

---

### User Story 3 - Compare two designs in one chart (Priority: P1)

Anna has run the O-ring setup with a friction of 0.01 and its duplicate with 0.05. She picks
both runs and sees the two curves in one chart, told apart by colour, by line style and by a
legend. A table next to it shows peak force, travel at the peak and force at the end for both,
and the difference of the second to the first. A line says in what the two runs differ: "the
friction of both contacts: 0.01 and 0.05".

**Why this priority**: Designers decide by comparing variants. It is also what the final
demo shows (#50): the two reference curves next to each other.

**Independent Test**: With two finished runs whose values are known, open the comparison.
Check both curves, the table of key values, the stated differences and the stated inputs that
differ. Add a run of another setup and an incomplete run and check the marks.

**Acceptance Scenarios**:

1. **Given** two finished runs, **When** the user compares them, **Then** one chart shows both
   curves over a common travel axis, each named in a legend by setup name and start time.
2. **Given** the comparison of the reference runs, **When** the table is shown, **Then** it
   lists for each run the peak force, the travel at the peak and the force at the end, and
   for the second run the difference to the first in N and in percent.
3. **Given** two runs of the same setup that differ only in the friction of their contacts,
   **When** they are compared, **Then** the comparison names that input and both values, and
   names nothing else.
4. **Given** a comparison that contains a run that is incomplete or not validated, **When**
   it is shown, **Then** that run's marks stand in the legend and in the table, and its
   highest force is not called a peak.
5. **Given** runs with different total travel, **When** they are compared, **Then** the axis
   runs to the largest travel and each curve ends where its run ends.
6. **Given** four runs in the comparison, **When** the user tries to add a fifth, **Then** it
   is refused with the limit.
7. **Given** a run in the comparison that is deleted meanwhile, **When** the comparison is
   opened again, **Then** it shows the remaining runs and says that one run no longer exists.
8. **Given** the reference run and the run of its duplicated setup, whose parts were renamed,
   **When** they are compared, **Then** the parts and contacts are paired through the shared
   geometry, and the comparison names "the friction of both contacts: 0.01 and 0.05".
9. **Given** two runs whose setups use different stored geometries, **When** they are
   compared, **Then** the comparison says that the geometry differs, compares the model and
   the run settings, and names no input of a part or contact.

---

### User Story 4 - Take the numbers out of the platform (Priority: P2)

Anna needs the curve in a spreadsheet for a design review. She exports the curve of a run, or
of a whole comparison, as a table file whose header says which run it is and how it is marked.

**Why this priority**: Results that cannot leave the platform do not reach the people who
decide. It comes after the chart because the chart already answers the question.

**Independent Test**: Export the curve of a run with known values and compare the file with
the result point by point. Do the same for a comparison of two runs.

**Acceptance Scenarios**:

1. **Given** a run with a result, **When** the user exports the curve, **Then** they get a
   table file with one row per point, columns for travel in mm and force in N, and a header
   that names the setup, the run, its start time, the model and its marks.
2. **Given** a comparison, **When** the user exports it, **Then** the file contains the points
   of every compared run, each row naming its run.
3. **Given** a setup or part name that contains characters with a meaning in a spreadsheet,
   **When** the curve is exported, **Then** the name appears as text and nothing is run.
4. **Given** an incomplete run, **When** its curve is exported, **Then** the file carries the
   mark "incomplete" and the travel reached in its header.

---

### User Story 5 - Use the chart without a mouse and without colour (Priority: P1)

Clara works with the keyboard and a screen reader. She reaches the chart, hears its summary
(the key values in a sentence) and opens the same data as a table. David is colour-blind; he
tells the two curves apart by line style and by the legend. Both use the dark theme.

**Why this priority**: Spec 002 requires it of every screen. A chart is the place where it
is most often forgotten, so it is stated here and tested.

**Independent Test**: Run the accessibility checks on the result and the comparison in both
themes. Operate both with the keyboard only. Read the table alternative and compare it with
the curve.

**Acceptance Scenarios**:

1. **Given** a result, **When** the user asks for the table, **Then** they get every point of
   the curve as a table with headed columns and units, reachable by keyboard.
2. **Given** a comparison of two runs, **When** it is shown without colour, **Then** the curves
   can still be told apart, and the legend says which is which.
3. **Given** either theme, **When** the chart is shown, **Then** its lines, axes and texts meet
   the contrast rule of spec 002.
4. **Given** a chart, **When** a screen reader reaches it, **Then** it reads a text that names
   the run and its key values, or for an incomplete run the travel reached.

---

### User Story 6 - Look at the deformed seal (Priority: P3, stretch goal)

Anna wants to see where the seal is squeezed hardest. She opens the 3D view of a run, moves a
slider to 2.4 mm of travel and sees the deformed sector, coloured by contact pressure, with a
scale in MPa. She switches the field to stress.

**Why this priority**: It helps to understand a curve, and it is the picture people expect of
a simulation. It is a stretch goal: it is delivered only when user stories 1 to 5 are done,
and may be left out of the first release.

**Independent Test**: With a run whose stored states are known, open the 3D view, choose a
travel and a field, and compare the largest and smallest value shown with the known values.

**Acceptance Scenarios**:

1. **Given** a run with stored states, **When** the user opens the 3D view, **Then** they see
   the deformed parts at the last stored state, as the sector that was computed, in the
   viewer of spec 003.
2. **Given** the 3D view, **When** the user chooses a travel, **Then** the view shows the
   stored state nearest to it and says which travel that state has.
3. **Given** the 3D view, **When** the user chooses contact pressure or von Mises stress,
   **Then** the deformable parts are coloured by that field with a scale that states the unit
   and the smallest and largest value.
4. **Given** a run whose output holds no stored states, **When** the user opens the 3D view,
   **Then** the screen says that this run has no 3D result, and the curve still works.

---

### User Story 7 - Hand over a report of a run (Priority: P3)

Anna wants a page she can attach to a design review that says what was simulated. She exports
the report of a run: one page with the parts, their materials and values, the contacts, the
movement, the model, the marks, the key results and the chart.

**Why this priority**: It saves writing the inputs down by hand, but the chart and the curve
export already carry the result. Like the 3D view, it may be left out of the first release.

**Independent Test**: Export the report of a run, open it without a connection to the
platform, and check its contents against the run's snapshot and its result.

**Acceptance Scenarios**:

1. **Given** a run with a result, **When** the user exports the report, **Then** they get one
   page that shows, without a connection to the platform, the inputs from the run's snapshot,
   the model, the settings, the marks, the key values and the chart.
2. **Given** a setup or part name that contains characters with a meaning in a page, **When**
   the report is exported, **Then** the name appears as text and nothing is run.
3. **Given** an incomplete run, **When** its report is exported, **Then** it carries the mark
   "incomplete" and the travel reached at its top.

---

### Edge Cases

- **Several parts have a prescribed movement**: each has its own curve. The result names the
  part of each curve; the comparison uses, for each run, the curve of the part the user chose
  (REQ-RS-069), by default the first in part order.
- **The movement is not along one axis**: the travel is the distance along the movement's
  direction, and the force is the component along it. This holds for a full 3D run; for a
  sector run, whose movement is at most 1° off its axis (REQ-ME-013), the force is the
  component along the axis (REQ-RS-021).
- **A setup driven by a force, without a prescribed movement**: the run has a result; it says
  that there is no force–travel curve for it and why (REQ-RS-024).
- **The force is negative at some travel** (the seal pulls the part along): it is shown as
  negative; the axis includes zero. A comparison gives no percentage against a reference
  value that is zero or negative (REQ-RS-063).
- **The peak is at the last point** of a finished run: it is reported as the peak, with a note
  that the force was still rising at the end of the travel.
- **Two points have the same largest force**: the peak is the one at the smaller travel.
- **A run has only one converged step of the prescribed movement**: the curve has two points
  (the point at travel 0 of REQ-RS-003 and that step); the chart shows them, and the result is
  marked incomplete if the run is.
- **The run was retried** (REQ-RN-040): the result is that of the run's last attempt, and the
  marks say which settings it used. This holds also where the last attempt got less far than
  an earlier one: the user sees the shorter curve, marked as not validated.
- **The run is deleted while its result is open**: the screen says that the run no longer
  exists; exports made before stay with the user.
- **The run is deleted while its result is being read**: the reading stores nothing
  (REQ-RS-010).
- **The setup changed after the run**: the result and the report show the inputs of the run's
  snapshot, and say that the setup has changed since (REQ-RN-033).
- **The setup was renamed after the run**: results show the setup's current name; the report
  also states the name at the time of the run where it differs.
- **Reading is asked for twice at the same time**: it is done once.
- **The output is very large**: the curve is read from the small per-step values and is still
  available; only the part that is over its limit of REQ-RS-008 (in practice the 3D data) is
  refused with a plain reason. The run is unchanged.
- **Compared runs use different models** (a sector and full 3D): they are compared, and the
  marks say that one of them is full 3D and not validated.
- **A run from before this feature existed**: it has "no result" with that reason until a
  user who may change the setup uses "Read again" (REQ-RS-009). Opening it reads nothing.
- **A comparison address names a run the viewer may not see**: it is treated as a run that
  no longer exists, with the same words (REQ-RS-067).
- **A comparison address names more than four runs, or one run twice**: more than four are
  refused; a run named twice counts once (REQ-RS-061).
- **Only one run of a comparison is left**: the comparison shows that run's curve and key
  values and says that a comparison needs two runs (REQ-RS-067).

## Requirements *(mandatory)*

Requirements use EARS notation. REQ-IDs have the form `REQ-RS-NNN` (RS = Results) and MUST be
referenced by commits, tests and pull requests (Principle I). A **run**, its **attempts**,
**marks**, **snapshot** and states are those of spec 010. The **driven part** is a part with a
prescribed movement. **Travel** is the distance the driven part has moved along the direction
of its prescribed movement since that movement began. The **mounting force** is the force
that has to be applied to the driven part to move it: the component, along that direction, of
the reaction force on the driven part (REQ-RN-066), for the full circumference. It is positive
when the part has to be pushed in the direction of the movement and negative when the seal
pulls the part along. A **result** is what this feature reads from a run's output.

### Functional Requirements

**Reading the output of a run**

- **REQ-RS-001**: When a run that was not cancelled reaches a final state (finished,
  incomplete or failed, REQ-RN-031) with neither the retry of REQ-RN-040 nor the repeated
  attempt of REQ-RN-048 pending, and its last attempt has at least one converged step of the
  second step of REQ-RN-009, the system shall read the result of that attempt from the
  output files the run kept (REQ-RN-032, REQ-RN-060) and store it with the run, whether the
  setup is driven by a prescribed movement or by a force. A run in a final state gets no
  further attempt: running again with changed settings is a new run with its own result
  (REQ-RN-045). A cancelled run, and a run that converged in the fitting and seating step
  only, have no result (REQ-RS-055).
- **REQ-RS-002**: The system shall read results outside web requests. For every run, the
  system shall answer with exactly one of four states: "being read" (from the trigger of
  REQ-RS-001, or from "Read again" where the run has no available result, until the reading
  has ended), "available", "not available" (the reading failed and there is no earlier
  result; with the reason) and "no result" (nothing is read; with the reason: the run has
  not reached a final state or a retry is pending, was cancelled, has no converged step of
  the second step, or is older than this feature and was not read yet). An available result
  that is read again stays "available" (REQ-RS-009).
- **REQ-RS-003**: The system shall read, for every driven part, its travel and the force on
  it at every converged step of the second step of REQ-RN-009, and shall leave out the steps
  of the first step (fitting and seating) with one exception: the point at travel 0 shall be
  the last converged step of the first step.
- **REQ-RS-004**: The system shall read the travel, the simulation time and the force on each
  rigid part from the output that spec 010 requires of every attempt (REQ-RN-066). For the
  curve and the key values it shall need nothing else from a run than that output, the
  force scale factor in the run's metadata (REQ-RN-005), for a sector the axis recorded
  with the run's copy of the mesh (spec 009), and the prescribed movement (its direction
  and total travel) in the run's snapshot.
- **REQ-RS-005**: If the output of a run does not contain what REQ-RS-004 requires, is cut off,
  or is not in the form the solver writes, then the system shall set the result to "not
  available" with a plain reason and shall leave the run and its files unchanged.
- **REQ-RS-006**: The system shall read a result only with fixed, repeatable rules, so that the
  same output always gives the same result. It shall store with every result the version of
  the reading rules that produced it and shall state that version in the exports, so that a
  difference after "Read again" can be explained.
- **REQ-RS-007**: The system shall treat the output files as untrusted input: a malformed file
  shall never cause anything other than the result "not available".
- **REQ-RS-008**: The system shall read the curve and the key values from the per-step values
  of REQ-RN-066 (time, travel, forces) separately from the node and element values that only
  the 3D view needs. Each of the two shall have its own size limit, one setting of the
  operator each, with a default stated in the plan and documented with the other settings
  (spec 001). If the per-step values are larger than their limit, then the system shall set
  the result to "not available" with that reason; if only the 3D data are larger than
  theirs, the curve shall stay available and the run shall have no 3D result (REQ-RS-093).
- **REQ-RS-009**: The system shall let a user who may change the setup ask to read the result
  of a run again, where the result is "available" or "not available", the run is older than
  this feature, or the result is "being read" but no reading has been started for it yet (the
  start at the end of the run was lost), and shall refuse every other user as in REQ-OW-021.
  While a reading of the run is in progress, a further request to read it shall not start a second
  reading. While an available result is read again, the system shall keep showing it
  to every viewer, in comparisons and in exports, with the note that it is being read again,
  and shall replace it only when the new reading has succeeded. If the new reading fails,
  then the system shall keep the earlier result "available" and shall show with it that the
  last reading failed, when and why. A cancelled run and a run without a converged step of
  the second step cannot be read (REQ-RS-055).
- **REQ-RS-010**: When a run is deleted (REQ-RN-035, REQ-RN-036), the system shall delete its
  result. A reading shall check that the run still exists, under the lock that changes of a
  setup's runs take, before it stores a result, and shall store nothing for a deleted run.
- **REQ-RS-011**: Only the solver adapter shall know the file formats of the solver; the
  results feature shall receive positions, forces, states and fields from it, so that another
  solver can be used without changing this feature (Principle V).

**The force–travel curve**

- **REQ-RS-020**: The system shall provide, for every driven part of a run with an available
  result, a curve of the mounting force in N over the travel in mm, with one point at travel 0
  and one for every converged step of the prescribed movement.
- **REQ-RS-021**: Where the run's model is a sector, the mounting force shall be the
  component, along the axis of the sector, of the reaction force in the output files, which
  holds the value of the sector (REQ-RN-066), multiplied by the force scale factor in the
  run's metadata (360° divided by the sector angle, REQ-RN-005), exactly once. It is
  positive when the part has to be pushed in the direction of its movement. The components
  across the axis shall not enter the mounting force: they cancel over the full ring. The
  travel of a sector run shall be the travel along the movement that REQ-RN-066 reports,
  which is at most 1° off the axis (REQ-ME-013). The system shall state with the result
  that the force is that of the full ring and which sector angle was computed. Where the
  model is full 3D, the system shall not scale the force and shall say so.
- **REQ-RS-022**: The system shall not smooth, fit or interpolate the curve; every point shall
  be a step the solver converged.
- **REQ-RS-023**: Where the model is full 3D, also where a driven part's movement is not
  along one coordinate axis, the travel shall be the distance along the direction of the
  movement and the force the component along it. For a sector, REQ-RS-021 applies.
- **REQ-RS-024**: If a run has no part with a prescribed movement, then its result shall be
  "available" without a curve and without key values, and shall state that reason.
- **REQ-RS-025**: The system shall state with every curve its units, the driven part, the total
  travel of the prescribed movement and the travel reached.

**Key values**

- **REQ-RS-030**: For a finished run, the system shall provide the peak force (the largest
  mounting force of the curve), the travel at the peak (the smallest travel at which it
  occurs) and the force at the end of the travel.
- **REQ-RS-031**: If the peak of a finished run is at the last point of its curve, then the
  system shall say that the force was still rising at the end of the travel.
- **REQ-RS-032**: For an incomplete run, the system shall provide the highest force reached,
  the travel at that force and the travel reached against the total travel, and shall not
  call any value "peak force" or "force at the end" (REQ-RN-047).
- **REQ-RS-033**: The screens and the report shall show forces with two decimal places in N
  and travel with two decimal places in mm; the programming interface and the curve export
  shall give the stored values without rounding, with enough digits that reading them back
  gives the same number.

**Marks and what a result may claim**

- **REQ-RS-040**: Wherever the system shows or exports a result (result screen, comparison,
  curve export, report, programming interface), it shall show the run's marks (REQ-RN-063):
  whether it is validated, every automatic or user change to the geometry or settings, the
  model, and whether it is incomplete.
- **REQ-RS-041**: The system shall show a result that is not validated with a visible mark
  that does not rely on colour alone, and shall name the reason next to the key values.
- **REQ-RS-042**: While a setup input differs from the run's snapshot (REQ-RN-033), the result
  shall say that the setup has changed since this run.

**Result screen**

- **REQ-RS-050**: The workspace shall offer, for every run in the run list (REQ-RN-055), a
  result screen that shows the chart of the mounting force over the travel, the key values,
  the marks, the model with the statement of REQ-RS-021, and the actions "Compare" and "Export
  curve", and "Export report" once the report is delivered (user story 7).
- **REQ-RS-051**: The chart shall have a travel axis in mm from 0 to the total travel and a
  force axis in N that includes zero, both labelled with quantity and unit, and shall mark the
  point of the peak force of a finished run.
- **REQ-RS-052**: Where a run is incomplete, the chart shall label the range between the
  travel reached and the total travel as not computed.
- **REQ-RS-053**: While a result is "being read", the result screen shall say so and shall show
  the result without a reload once it is available. While an available result is read again
  (REQ-RS-009), the screen shall keep showing it with the note that it is being read again.
- **REQ-RS-054**: If a result is "not available", then the result screen shall show the reason
  and no chart, and shall offer "Read again" to users who may change the setup.
- **REQ-RS-055**: If a run ended without a converged step of the second step of REQ-RN-009 or
  was cancelled, then the result screen shall say that the run has no result and show the
  run's reason (REQ-RN-043); the system shall not read or store a result for it, whatever
  output the run kept. If only the reading finds that no such step converged, then the
  system shall answer with the same "no result" and store no curve. For every other "no
  result" of REQ-RS-002 the screen shall show its
  reason, and for a run older than this feature it shall offer "Read again" to users who may
  change the setup.
- **REQ-RS-056**: When the user points at or moves the keyboard focus to a point of the curve,
  the chart shall show the travel and the force of that point.
- **REQ-RS-057**: Where a run has several driven parts, the result screen shall let the user
  choose the part whose curve is shown, and shall show the first in part order by default.

**Comparison**

- **REQ-RS-060**: The system shall let a user compare two to four runs they may see, of the
  same setup or of different setups, and shall show their curves in one chart over a common
  travel axis that runs to the largest total travel.
- **REQ-RS-061**: If a user tries to choose more than four runs for a comparison, or a run
  without an available curve, then the system shall refuse it with the reason. An address
  (REQ-RS-066) that names more than four different runs shall be refused with that reason,
  which names no run; a run named twice shall count once. For a run of an address that has
  no available curve, REQ-RS-067 applies.
- **REQ-RS-062**: The comparison shall name every curve in a legend by the setup's name and
  the run's start time, and shall tell the curves apart by line style as well as by colour.
- **REQ-RS-063**: The comparison shall show a table with the key values of every compared run
  (REQ-RS-030 or REQ-RS-032) and, for every other run, the difference of each key value to
  the reference run, for forces in N and in percent and for travel in mm. The reference run
  is the first run the user chose, which is the first in the address of REQ-RS-066; the user
  shall be able to make another run the reference. Where the reference value of a force is
  zero or negative, the comparison shall give the difference in N only. Differences are
  stated only between two finished runs (REQ-RS-064).
- **REQ-RS-064**: For each pair of a compared run and the reference run in which either of
  the two is incomplete, also where the reference run is the incomplete one or both are,
  the comparison shall show their values (peak force or highest force reached, REQ-RS-030
  or REQ-RS-032) side by side, shall say which run is incomplete, and shall state no
  difference of forces, of the travel at them, or of the forces at the end (REQ-RN-047). The
  pairs of the same comparison in which both runs are finished keep their differences.
- **REQ-RS-065**: The comparison shall state in which inputs of their snapshots the compared
  runs differ, among materials and their values, fixations, movements, forces, contacts and
  their friction, mesh sizes, the model and the run settings, each with the values of every
  run. Where the snapshots refer to the same stored geometry, it shall pair the parts by the
  body of that geometry they stand for, whatever their names, and the contacts by the pair of
  parts they join. Where the snapshots refer to different stored geometries (also after a new
  upload of the same file), it shall say that the geometry differs, shall compare only the
  model and the run settings, and shall name no input of a part or contact.
- **REQ-RS-066**: The comparison shall be reachable by an address that names the compared
  runs in their order and, for each run, the driven part whose curve is shown (REQ-RS-069),
  so that it can be opened again and passed on to a colleague.
- **REQ-RS-067**: When a comparison is opened from an address, the system shall first check,
  for each run, that it exists and that the viewer may see it. If a run no longer exists, or
  the viewer may not see it, then the comparison shall show the remaining runs and say that
  one run no longer exists, in the same words for both cases and without any other
  statement about that run, so that it does not reveal a run the viewer may not see. If a
  run the viewer may see has no available curve (its result is being read, is not available,
  or it has none), then the comparison shall show the other runs and shall name that run
  with its state instead of a curve; where that run is the reference, the next run in the
  address shall be the reference. If only one curve remains, the comparison shall show it
  with its key values and say that a comparison needs two runs.
- **REQ-RS-068**: The setup list or the run list shall let the user choose runs for a
  comparison, also runs of different setups.
- **REQ-RS-069**: The comparison shall show, for each run, the curve of one driven part: the
  first in part order by default. Where a run has several driven parts, the comparison shall
  let the user choose the part, and where the runs are paired through the same geometry
  (REQ-RS-065), choosing a part for one run shall choose the paired part for the others.

**Export**

- **REQ-RS-070**: The system shall let a user export the curve of a run as a table file with
  one row per point, the columns travel in mm and mounting force in N with the units in the
  column names, a full stop as the decimal sign, and a header that names the setup, the run,
  its start time, the driven part, the model with the statement of REQ-RS-021, the key values
  and the marks.
- **REQ-RS-071**: The system shall let a user export a comparison as one table file that holds
  the points of every compared run, with a column that names the run of each row.
- **REQ-RS-072**: Where the report is delivered (user story 7), the system shall let a user
  export a report of a run as one self-contained
  page that can be opened without a connection to the platform and printed. It shall contain
  the setup's name, the run's start time and who started it, the inputs of the run's snapshot
  (parts, materials and their values, fixations, movements, forces, contacts with friction,
  mesh sizes), the model, the settings, the marks, the key values, the chart, the version of
  the platform and of the reading rules (REQ-RS-006), and the version of the solver the run
  used where the run recorded it. (The metadata of spec 010, REQ-RN-063, does not record the
  solver version yet; until it does, the report says that it was not recorded.)
- **REQ-RS-073**: The exports shall write every name and text a user entered as text only, so
  that it is never run as a formula by a spreadsheet or as markup or a script by a browser.
- **REQ-RS-074**: The exports of an incomplete run shall carry the mark "incomplete" and the
  travel reached in their header.
- **REQ-RS-075**: The exports shall not contain the geometry file, the mesh or the solver
  input.

**Accessibility**

- **REQ-RS-080**: The result screen and the comparison shall offer the data of every chart as
  a table with headed columns and units, reachable and readable by keyboard and screen reader.
- **REQ-RS-081**: Every chart shall have a text alternative that names the run and its key
  values, or for an incomplete run the travel reached.
- **REQ-RS-082**: The screens of this feature shall follow the accessibility and theme
  behaviour of spec 002 (both themes, contrast, keyboard, supported browsers) and the design
  language of spec 007, and shall take chart colours from the shared design definitions.

**3D result view (stretch goal)**

- **REQ-RS-090**: Where a run's output holds stored states, the system shall offer a 3D view of
  the run that shows its parts in their deformed shape at a stored state, as the sector or
  the full model that was computed, in the viewer of spec 003.
- **REQ-RS-091**: The 3D view shall let the user choose a travel, shall show the stored state
  nearest to it, and shall state the travel of the state shown.
- **REQ-RS-092**: The 3D view shall let the user colour the deformable parts by contact
  pressure or by von Mises stress, with a scale that states the field, the unit (MPa) and the
  smallest and largest value of the state shown, and that can be read without telling red
  from green.
- **REQ-RS-093**: If a run's output holds no stored states, then the system shall say that the
  run has no 3D result and shall still provide its curve.
- **REQ-RS-094**: The output of a run shall contain, at stored states that cover the
  prescribed movement, the positions of all nodes and, for the deformable parts, the stress
  and the contact pressure. This is a requirement on the solver input that spec 010
  generates, and applies only once the 3D view is delivered.
- **REQ-RS-095**: The 3D view shall state the smallest and largest value of the chosen field
  as text, as the alternative for users who cannot see the view.

**Interface, access and logging**

- **REQ-RS-100**: The system shall offer every operation of this feature (state of a result,
  curve, key values, comparison, read again, both exports, and the 3D data once delivered)
  through the documented programming interface under `/api/v1`, and the screens shall use
  only that interface.
- **REQ-RS-101**: The system shall let every signed-in user who may see a run (REQ-RN-050) see
  its result, its comparison with other runs and its exports, and shall refuse a client that
  is not signed in as in spec 004.
- **REQ-RS-102**: The operation "read again" changes a setup's run. It shall be offered under
  the run's address below its setup (`/api/v1/setups/{setupId}/runs/{runId}`, as the run
  operations of spec 010), so that the ownership check of REQ-OW-060 and REQ-OW-061 covers
  it. The operations that only read (result, comparison, exports) need not be there.
- **REQ-RS-103**: When a result has been read, could not be read, or is read again, the system
  shall write one structured log event that names the run, the outcome, the reason if there
  is one, and the time it took, and no content of the output files.

**Reference case and quality gates**

- **REQ-RS-110**: When CI runs, a test shall read a stored output whose travel and forces
  are known and shall fail unless every point of the curve and every key value, as the
  programming interface gives them (REQ-RS-033), equals the known value within a relative
  difference of 1e-9 (the scaling of a sector is a floating-point multiplication), for a
  sector model, also one whose movement is 1° off its axis, and for a full 3D model.
- **REQ-RS-111**: When the validation test of issue #76 runs the reference case of spec 003
  on the platform with the project partner's material values and default settings, it shall
  take the key values and the curve from this feature and shall pass only if they agree with
  the project partner's values for the full model within the tolerance of the table below.
  This requirement states the criterion of that test (Principle II); it is not a condition
  for delivering this feature, which is tested by REQ-RS-110.

  | Friction | Peak force | Travel at the peak | Force at 4.0 mm |
  |----------|------------|--------------------|-----------------|
  | 0.01 | 3.89 N | 2.43 mm | 0.61 N |
  | 0.05 | 5.18 N | 2.62 mm | 2.23 N |

  Tolerance: peak force within ±5 %, travel at the peak within ±0.15 mm, and the force
  within 0.4 N of the project partner's curve at every point of the platform's curve with a
  travel from 1.7 to 4.0 mm. For that, the test interpolates the project partner's curve
  linearly at the travel of each such point; this interpolation exists only in the test and
  never in a result (REQ-RS-022). The project partner's reference curve is kept as numbers
  in the test data (reference results may appear in tests; AGENTS.md, rule 8). The reasons
  are the different solver, mesh and incompressibility treatment; reruns in spike #21 were
  within −2.8 % to +3.5 % of the peak, within 0.1 mm of its position and within 0.30 N of the
  curve from 1.7 to 4.0 mm. The curve is checked from 1.7 mm because the seal first touches
  the housing there (ADR-014); before it the force is close to zero and depends on how the
  seal was seated. The force at 4.0 mm is checked only through the 0.4 N band, which is wide
  against the 0.61 N at a friction of 0.01: the end of the curve is a weak check, the peak
  is the strong one. Because the curve is not interpolated (REQ-RS-022), the peak can be
  found only as closely as the solver's steps lie: the test runs with the default largest
  step of REQ-RN-010, which must stay well below the 0.15 mm allowed for the peak's travel.
- **REQ-RS-112**: When CI runs, the tests of this feature shall run with the existing gates:
  lint, type checks, boundary checks, accessibility checks, and coverage at or above 70 % for
  backend and frontend.

### Key Entities

- **Result**: What this feature read from the output of a run's last attempt. Has a state
  ("being read", "available", "not available", "no result"), a reason where it is not
  available or there is none, the time it was read, the version of the reading rules, and the
  curves and key values; where it is read again, also that note, and the time and reason of
  a later reading that failed. Belongs to exactly one run and is deleted with it.
- **Curve**: The mounting force over the travel for one driven part of a run: a list of points
  (travel in mm, force in N), the total travel, the travel reached, the model and the factor
  by which the force was scaled.
- **Key values**: Peak force, travel at the peak and force at the end for a finished run;
  highest force reached, its travel and the travel reached for an incomplete one.
- **Comparison**: Two to four runs chosen by a user, in an order whose first run is the
  reference, each with the driven part whose curve is shown. Not stored; named by its
  address.
- **Stored state** (3D view): The deformed positions and fields of the model at one travel.
- **Run, attempt, marks, snapshot** (spec 010): unchanged; the result reads them and never
  changes them.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For a stored output with known values, 100 % of the curve's points and key
  values equal the known values.
- **SC-002**: A designer who opens a finished run sees its curve and key values in under
  2 seconds.
- **SC-003**: The result of the reference run is available within 30 seconds after the run
  has ended.
- **SC-004**: A designer puts the two reference runs (friction 0.01 and 0.05) into one chart
  in under 1 minute, without help, and can say which inputs differ.
- **SC-005**: In the tests, 0 results of incomplete or not validated runs are shown or
  exported without their mark, on the screens, in both exports and in the comparison.
- **SC-006**: The result screen and the comparison pass the automated accessibility checks in
  both themes with 0 violations, and every value of a chart can be read from its table.
- **SC-007**: 100 % of the malformed outputs in the tests give the result "not available" with
  a reason, and none ends in an error of the platform.
- **SC-008**: The exported curve, opened in a spreadsheet, shows the same numbers as the
  programming interface for 100 % of its rows.
- **SC-009**: Test coverage for backend and frontend stays at or above 70 %.

## Assumptions

- **Order of delivery** (the plan may refine it): first reading the output, the curve and the
  key values through the programming interface (#107); then the result screen, the
  comparison and the curve export (#108); then, only if time allows, the report and the 3D
  view (#109), in that order.
- **Spec 010 states what a run writes** (REQ-RN-066, after the review of pull request 135):
  for every converged step the simulation time and its step, the travel of each part with a
  prescribed movement counted from the start of the second step, the force on each rigid
  part, the contact gap and contact pressure, node displacements and element stresses, as
  values of the sector, with the force scale factor in the metadata (REQ-RN-005). This
  specification reads that output and scales the force (REQ-RS-003, REQ-RS-021, REQ-RS-094).
  If spec 010 is merged with other numbers or wording, the references here are updated before
  this specification is approved.
- **Results exist only after an attempt has ended.** A curve that grows while the run is
  still running is not part of this feature; the progress of spec 010 (REQ-RN-053) covers a
  running run.
- **Only the last attempt of a run has a result.** The output of an earlier attempt that was
  retried is kept by spec 010 but not shown, also where the earlier attempt got further than
  the last one.
- **The tolerance of REQ-RS-111 belongs to the validation test of issue #76**, not to the
  success criteria of this feature. It is a proposal from the reruns in spike #21 and issue #76,
  until the project partner answers the question on tolerances (#75). The project
  partner's values are for the full model and may appear in specs and tests; the partner's
  files do not (AGENTS.md, rule 8).
- **Friction, materials and geometry are not varied by this feature.** A comparison uses runs
  that already exist; a parameter study is a later feature.
- **No interpretation.** The platform reports numbers and marks. It does not say whether a
  force is acceptable. An AI explanation of results is not part of this feature
  (Principle IV would apply to it).
- **No measured data.** Comparing a run with test-bench measurements uploaded by the user is
  out of scope.
- **User stories 6 and 7 may be left out of the first release.** Their requirements
  (REQ-RS-072, REQ-RS-090 to REQ-RS-095, and the parts of REQ-RS-073 and REQ-RS-074 on the
  report) apply only once they are delivered.
- **No animation and no PDF.** The 3D view shows one state at a time; the report is a page
  that the browser can print.
- **Fields of the 3D view** are contact pressure and von Mises stress only. Strain, reaction
  forces per node and other fields are out of scope.
- **Units** are mm, N and MPa everywhere, as in spec 003.
- **How long results are kept** follows the run: a result lives as long as its run
  (spec 010 decides how long runs and their files are kept).
- **Groups** (the groups specification, once approved) change who may change a setup and so
  who may ask to read again; they do not change who may see results.
- **Dependencies**: runs, their output files, snapshots and marks (spec 010); the solver
  adapter and its collect step (spec 008); the sector model and its scaling (ADR-014, spec
  009); ownership (spec 006); sign-in (spec 004); setups and the viewer (spec 003); the error
  format and the job queue (spec 001); screens, theme and design language (specs 002 and
  007).
