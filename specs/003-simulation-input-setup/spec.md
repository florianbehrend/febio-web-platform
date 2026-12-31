# Feature Specification: Simulation Input Setup

**Feature Branch**: `feat/simulation-input-setup`

**Created**: 2026-12-01

**Status**: Approved (2026-12-03, pull request #11)

**Input**: User description: "Simulation input setup: everything a product designer (not a simulation expert) must provide so that a model is ready for simulation. Builds on the backend foundation (spec 001) and frontend foundation (spec 002). Scope: geometry upload (STEP, IGES, Parasolid provided by the project partner) with content validation and a list of the parts found; a material library with predefined materials and user-created materials; assignment of one material to each part; interactions (contact pairs with a coefficient of friction); loads and boundary conditions (fixing parts, prescribing a movement, loads); a maximum mesh size per part; a deterministic readiness check that says whether a setup is ready for simulation and what is missing; all of it available through the documented REST API and through input screens, and persisted. Reference case: the project partner's O-ring seal example. Out of scope: generating the mesh, running the simulation, solver input generation and solver integration, result visualisation and reports, authentication, AI assistance, in-app CAD modelling, automatic use of symmetries."

**Sources**: the project partner's kickoff slides "Basic Information & Requirements" (2026-11-04),
the project partner's slides "Example Model" (2026-11-30), consultation Q&A notes, and the provided CAD
models (`Models v1`: `circular_model`; `Models v2`: `oring_assembly`).

## Clarifications

### Session 2026-12-01

- Q: Does this feature cover the backend API, the frontend screens, or both? → A: Both, in
  one spec.
- Q: Are boundary conditions, loads and contacts applied to whole parts or to individual
  surfaces of a part? → A: Whole parts. Selecting individual surfaces is out of scope.
- Q: The bodies in the provided files have no meaningful names (`Assembly`, `Assembly.2`,
  `Assembly.3`). How does the user tell the parts apart? → A: A 3D preview of the uploaded
  model that highlights the selected part, and the user can rename parts.
- Q: When someone edits a material in the library, should setups that already use it change
  too, or keep the values they had when the material was assigned? → A: Setups keep their
  own copy of the values. A later edit or deletion in the library does not change the
  setup; the setup shows that the library version has changed and offers to update.
- Q: How should a designer enter a new rubber (hyperelastic) material: only by typing the
  model's coefficients, or also from the Shore A hardness? → A: Both. The user can type the
  coefficients, or enter a Shore A hardness and let the system fill in estimated Neo-Hooke
  coefficients with a fixed formula; the user sees and can adjust them before saving, and
  the material is labelled "estimated from hardness".
- Q: Should a designer be able to duplicate an existing setup to change one value without
  entering everything again? → A: Yes. "Duplicate" creates an independent full copy
  (geometry, part names, materials, boundary conditions, loads, contacts, mesh sizes) under
  a new name.
- Q: When a designer fixes or moves a whole part, is that part treated as a stiff body that
  keeps its shape, or as a part that can still deform? → A: Stiff by definition. A part
  that is fixed or moved is "held stiff": it keeps its shape. It still needs a material.
  The readiness check blocks a setup in which no part is left free to deform and warns
  when a part with a rubber material is held stiff.

### Session 2026-12-02 (review of pull request #11)

- Q: Can a setup stay in "processing" for ever when no worker picks up the import? → A: No.
  Processing has a time limit (default 10 minutes); after it the import counts as failed
  and the designer can upload again (REQ-SI-029).
- Q: What happens when a setup is deleted while its upload is being processed? → A: The
  deletion works at once and no file of that upload is left behind (REQ-SI-009).
- Q: Where is "held stiff" defined? → A: In this spec, not only in the planning notes:
  REQ-SI-057 and REQ-SI-059 now state what such a part can and cannot do.
- Q: What if two changes to the same setup arrive at the same moment? → A: They are applied
  one after the other, and the later one is refused if the result would break a rule
  (REQ-SI-096).

### Session 2026-12-06 (quickstart walk-through, T096)

- Q: A failed upload stays as a red error on the Geometry step, also after a reload and
  after leaving the setup, although the previous geometry is still in use. Should it? →
  A: No. The failure is shown in red only while the setup has no usable geometry;
  otherwise it is a neutral note. Either way the designer can dismiss it, and it stays
  dismissed (REQ-SI-104 to REQ-SI-106).

### Session 2026-12-14 (issue 55, review of pull request #37)

- Q: A setup is ready and the designer uploads a replacement geometry. While that file is
  processed the parts may be about to change. Is the setup still "ready"? → A: No. While a
  replacement is being processed the report has a blocking finding for it, next to the
  findings of the geometry still in use, so a run cannot start on parts that are about to
  be replaced (REQ-SI-081, REQ-SI-082). This matches duplicating, which is refused in the
  same state (REQ-SI-008). A replacement that failed does not block: the geometry in use
  stays as it is (REQ-SI-029).

### Session 2026-12-16 (issue 56)

- Q: A maximum mesh size of 0.000000001 mm is accepted today, and a later meshing job would
  try to create an enormous number of elements. What is the smallest size allowed? → A:
  0.01 mm for every part, the value below which the default never goes either (research
  R14). It refuses sizes that can only be a mistake; it does not promise that a run at
  0.01 mm finishes in a useful time, which is for the mesh generation feature to judge
  (REQ-SI-072).
- Q: A part can be smaller than 0.01 mm in every direction. It keeps the default of 0.01 mm,
  which is larger than the part itself, and the Mesh step says so. Should the readiness
  check say it too, and does it stop a run (issue 129)? → A: The readiness report contains
  a warning that names the part and leads to the Mesh step. It does not make the setup "not
  ready": such a part is most likely a leftover in the file, and whether it can be meshed is
  for the mesh generation feature to decide (REQ-SI-073). The warning looks only at the
  largest dimension: a part that is thinner than 0.01 mm in one direction only, such as a
  sheet of 10 × 10 × 0.005 mm, gets no warning and is left to the mesh generation feature
  (issue 44).

### Session 2026-12-16 (issue 116)

- Q: A Yeoh material accepts any finite C20 and C30, because good materials can have a
  negative C20. Some sets of values make the rubber lose its stiffness at larger strains,
  and a D1 value typed in as the bulk modulus is far too small. Should such values be
  refused? → A: No. They are saved, and the system warns: a material can still be usable at
  the small strains of one run (REQ-SI-108).
- Q: Where is the warning shown? → A: In the material form while the values are entered,
  with the material in the library, and in the readiness report of every setup in which a
  part holds such a material (REQ-SI-108, REQ-SI-089).
- Q: From which value on is the bulk modulus reported as too small? → A: Below 100 times
  C10, which is a Poisson's ratio of about 0.49 at small strains. The reference values
  (K = 2000 MPa, C10 = 0.3901 MPa) are far above it. The rule is for Yeoh materials only,
  where the form asks for K and data sheets give D1.

### Session 2026-12-17 (issue 120)

- Q: When the form of the material dialog is taller than the dialog, the message after a
  refused save is below the visible area, so "Save" seems to do nothing. What should the
  dialog do? → A: It scrolls to what explains the refusal: the message for the form
  together with its action, or else the first field that has a message. Nothing else
  changes: the message is announced once as before, and the focus stays where it is
  (REQ-SI-109).

## User Scenarios & Testing *(mandatory)*

The user of this feature is a product designer at the project partner who knows the component and its
materials but is not a simulation expert. "Setup" below means one simulation setup: one
uploaded geometry plus all inputs entered for it.

### User Story 1 - Upload a geometry and identify its parts (Priority: P1)

A designer creates a new setup, gives it a name and uploads a CAD file of their component.
The system checks the file, reads it and shows the parts it contains in a list and in a 3D
preview. Selecting a part in the list highlights it in the preview, and the reverse. The
designer renames the parts to something meaningful, for example "Housing", "Seating" and
"O-Ring".

**Why this priority**: Every other input refers to a part. Without an uploaded geometry and
identifiable parts, nothing else in this feature can be entered.

**Independent Test**: Upload the provided `oring_assembly.step`; the setup shows three
parts, each can be highlighted in the preview and renamed, and the names are still there
after reloading the page.

**Acceptance Scenarios**:

1. **Given** a new setup, **When** the designer uploads `oring_assembly.step`, **Then**
   the upload is confirmed at once, the setup shows that the file is being processed, and
   when processing finishes it lists three parts.
2. **Given** a processed geometry, **When** the designer selects a part in the list, **Then**
   that part is highlighted in the 3D preview; **When** they click a part in the preview,
   **Then** it is selected in the list.
3. **Given** a processed geometry, **When** the designer renames a part to "O-Ring", **Then**
   the new name is shown everywhere the part appears and is kept after a reload.
4. **Given** a new setup, **When** the designer uploads the provided 699-byte
   `oring_assembly.stp` (which has a STEP file extension but is not STEP content),
   **Then** the upload is rejected with a message that the file is not a readable STEP file,
   and the setup keeps its previous state.
5. **Given** a new setup, **When** the designer uploads a file in a format that is not
   supported, **Then** the upload is rejected with a message naming the supported formats.
6. **Given** a setup with a processed geometry, **When** the designer uploads the provided
   `circular_model.stp` instead, **Then** after confirmation the old geometry and all
   inputs that referred to its parts are replaced by the parts of the new file.
7. **Given** a setup with a processed geometry, **When** the designer uploads the provided
   `circular_model.igs` and its processing fails, **Then** the setup shows a neutral
   note naming the file and the reason and saying that the previous geometry is still in
   use; **When** they dismiss the note, **Then** it is gone, also after a reload, and the
   parts and inputs are unchanged.

---

### User Story 2 - Choose and create materials, assign them to parts (Priority: P1)

The designer opens the material library, sees the predefined materials with their
properties, and assigns one to each part. For a rubber compound that is not in the library,
they create a new material by choosing a material model and typing in its parameters, and
then assign it.

**Why this priority**: Material behaviour is one of the three inputs the project partner names for
every simulation, and the project partner stated explicitly that users must be able to enter their
own materials.

**Independent Test**: With a processed geometry, assign the predefined steel to two parts,
create a custom hyperelastic material and assign it to the third; all three assignments are
shown and kept after a reload. Material library management alone can be tested without any
geometry.

**Acceptance Scenarios**:

1. **Given** the material library, **When** the designer opens it, **Then** it lists at
   least a predefined steel (linear elastic, E = 210000 MPa, density 7850 kg/m³) and a
   predefined rubber 50 Shore A (hyperelastic, density 1400 kg/m³), each with all parameter
   values and units.
2. **Given** the material library, **When** the designer creates a material with model
   "linear elastic", a name, Young's modulus, Poisson's ratio and density, **Then** the
   material appears in the library and can be assigned to parts.
3. **Given** the create-material form, **When** the designer enters a negative Young's
   modulus or leaves a required parameter empty, **Then** the material is not saved and
   each invalid field is marked with the reason.
4. **Given** a processed geometry, **When** the designer assigns a material to a part,
   **Then** the part shows that material; assigning another material replaces the first.
5. **Given** a predefined material, **When** the designer tries to edit or delete it,
   **Then** this is not possible, and they are offered to create a copy to change instead.
6. **Given** a custom material that is assigned to a part in a setup, **When** the designer
   edits or deletes it in the library, **Then** the part in the setup keeps the name and
   values it was assigned with, and the setup shows a note that the library material has
   changed or was deleted.
7. **Given** a part whose assigned material has since been edited in the library, **When**
   the designer chooses "update to library version", **Then** the part takes the current
   library values and the note disappears.
8. **Given** the create-material form with the model Neo-Hooke, **When** the designer
   chooses "from Shore A hardness" and enters 50, **Then** the form fills in estimated
   coefficients that the designer can still change, and after saving the material is shown
   in the library with the label "estimated from hardness" and the hardness 50 Shore A.

---

### User Story 3 - Define boundary conditions and loads (Priority: P1)

The designer states how the component is held and moved: which parts are fixed and in which
directions, and which part is moved by how much in which direction. Where needed they add a
force on a part.

**Why this priority**: Loads and boundary conditions are the third mandatory input. Without
them a setup cannot be simulated.

**Independent Test**: With a processed geometry, fix one part in all directions and give
another part a movement of 4.0 mm in −y; both entries are shown with part name, direction
and value, and are kept after a reload.

**Acceptance Scenarios**:

1. **Given** a processed geometry, **When** the designer marks the part "Seating" as fixed
   in x, y and z, **Then** the setup lists a fixation for "Seating" in those directions.
2. **Given** a processed geometry, **When** the designer gives the part "Housing" a movement
   of 4.0 mm in the −y direction, **Then** the setup lists that movement with its part,
   direction, value and unit.
3. **Given** a processed geometry, **When** the designer adds a force of a given size and
   direction on a part, **Then** the setup lists that force with its part, direction, value
   and unit.
4. **Given** a part that is fixed in y, **When** the designer gives the same part a movement
   in y, **Then** the entry is refused with a message that the part is already fixed in that
   direction.
5. **Given** a movement or force form, **When** the designer enters a direction of zero
   length or a non-numeric value, **Then** the entry is not saved and the invalid field is
   marked with the reason.
6. **Given** a part with a fixation or a prescribed movement, **When** the designer looks
   at the part list, **Then** the part is marked "held stiff" with a short explanation that
   it keeps its shape during the simulation; a part with only a force is not marked.

---

### User Story 4 - Define interactions between parts (Priority: P2)

The designer states which parts touch each other during the simulation and how much friction
there is between them, by picking two parts and entering a coefficient of friction.

**Why this priority**: Needed for any model with more than one part, such as the reference
seal, and the project partner highlighted friction as an input that changes results. A single-part
model can be set up without it.

**Independent Test**: With a processed geometry of three parts, add a contact between two
parts with friction 0.05; it is listed with both part names and the friction value and kept
after a reload.

**Acceptance Scenarios**:

1. **Given** a processed geometry, **When** the designer adds a contact between "O-Ring" and
   "Housing" with a coefficient of friction of 0.05, **Then** the setup lists that contact.
2. **Given** an existing contact between two parts, **When** the designer adds a second
   contact between the same two parts, **Then** it is refused with a message that this pair
   already has a contact.
3. **Given** the contact form, **When** the designer picks the same part twice or enters a
   negative coefficient of friction, **Then** the contact is not saved and the reason is
   shown.
4. **Given** an existing contact, **When** the designer changes its coefficient of friction
   from 0.05 to 0.01, **Then** the new value is shown and kept.

---

### User Story 5 - See whether the setup is ready for simulation (Priority: P2)

At any time the designer sees a readiness summary for the setup: either "ready for
simulation" or a list of exactly what is missing or wrong, each item linking to the place
where it can be fixed.

**Why this priority**: The designer is not a simulation expert and cannot judge alone
whether a setup is complete. The check is also what the later "run simulation" feature will
rely on. It only has value once stories 1 to 3 exist.

**Independent Test**: Enter the complete O-ring reference case and check that the setup is
reported as ready; remove the material from one part and check that the setup is reported
as not ready and names that part.

**Acceptance Scenarios**:

1. **Given** a setup with a processed geometry and nothing else, **When** the designer looks
   at the readiness summary, **Then** it says "not ready" and lists every part without a
   material, the missing fixation and the missing movement or load.
2. **Given** the complete O-ring reference case (see Reference Case), **When** the designer
   looks at the readiness summary, **Then** it says "ready for simulation" with no blocking
   items.
3. **Given** a ready setup, **When** the designer removes the material from one part,
   **Then** the summary changes to "not ready" and names that part.
4. **Given** a setup with three parts and no contacts, **When** the designer looks at the
   readiness summary, **Then** it shows a warning that no interactions are defined, and this
   warning alone does not make the setup "not ready".
5. **Given** the complete O-ring reference case with friction 0.05, **When** the designer
   duplicates the setup and changes the friction of both contacts to 0.01 in the copy,
   **Then** the copy is "ready for simulation" with friction 0.01 and the original still
   has friction 0.05.
6. **Given** a setup in which every part is fixed or moved, **When** the designer looks at
   the readiness summary, **Then** it says "not ready" because no part is left free to
   deform.

---

### User Story 6 - Set mesh sizes per part (Priority: P3)

The designer may set a maximum mesh size for each part, for example a fine one for the
rubber part. If they do nothing, each part has a default.

**Why this priority**: The values are needed when the mesh is generated in a later feature,
and the project partner's example gives them. Defaults make a setup complete without this step.

**Independent Test**: With a processed geometry, check that every part shows a default
maximum mesh size, change one part to 0.5 mm, and check that the value is kept after a
reload.

**Acceptance Scenarios**:

1. **Given** a processed geometry, **When** the designer opens the mesh settings, **Then**
   every part shows a default maximum mesh size in mm.
2. **Given** the mesh settings, **When** the designer sets the O-Ring's maximum mesh size to
   0.5 mm, **Then** that value is shown and kept.
3. **Given** the mesh settings, **When** the designer enters zero, a negative value, a
   value below 0.01 mm or a value larger than the part itself, **Then** the value is not
   saved and the reason is shown.

---

### Edge Cases

- The uploaded file is larger than the size limit: the upload is rejected with a message
  stating the limit, before the file is processed.
- The uploaded file is empty or cut off: it is rejected or its processing fails with a
  readable message; the setup keeps its previous geometry.
- The file has valid content but contains no solid bodies (only curves, or surfaces that
  do not enclose a volume): processing fails with a message that no solid parts were found
  and, for IGES files, a hint to export the model as STEP.
- Some surfaces of the file close into parts and others do not (as in the provided
  `circular_model.igs`): processing fails for the whole file, so that the designer never
  works on a model with a part silently missing.
- The file name contains path separators, very long names or unusual characters: the upload
  works and the original name is shown as text only; it never decides where the file is
  stored.
- Two parts in the file have the same name, or parts have no name: the system gives each
  part a distinct display name.
- The designer tries to rename a part to a name already used by another part of the same
  setup, or to an empty name: the rename is refused with the reason.
- Processing takes long or no worker is running: the setup stays in "processing", the page
  stays usable, and inputs that need parts are not offered until processing finishes. If
  processing has not finished after the time limit (default 10 minutes), the setup shows
  "processing failed" with that reason and the designer can upload again; a setup is never
  stuck in "processing".
- The designer deletes a setup while its upload is still being processed: the setup is
  deleted at once and no file of that upload is left behind, also when the processing
  finishes later.
- Processing fails for an internal reason: the setup shows "processing failed" with a
  readable message and offers to upload again.
- The designer replaces the geometry of a setup that already has assignments, boundary
  conditions or contacts: they are told that these will be removed and must confirm.
- The designer edits or deletes a custom material that is assigned in setups: the setups
  keep the values they were assigned with and stay as ready as they were; each affected
  part shows a note that the library material has changed or was deleted.
- Two materials are given the same name: the second is refused with the reason.
- The designer deletes a setup: its geometry file and all its inputs are removed after
  confirmation; materials in the library are kept.
- The designer duplicates a setup that has no geometry yet or whose geometry "failed": the
  copy is created with the name and without geometry or inputs.
- The same setup is open in two browser tabs and changed in both: the last saved change
  wins and a reload shows the stored state. If the two changes together would break a rule
  (for example a fixation in y in one tab and a movement in y in the other, saved at the
  same moment), the later one is refused with the reason.
- A setup is duplicated at the same moment as the original is deleted: either the
  duplication is refused because the original no longer exists, or the copy is complete
  and keeps its geometry.
- A coefficient of friction of exactly 0 (frictionless) is accepted; a value above 1 is
  accepted with a warning that it is unusually high.

## Requirements *(mandatory)*

Requirements use EARS notation. REQ-IDs have the form `REQ-SI-NNN` (SI = Simulation Input)
and MUST be referenced by commits, tests and pull requests (Principle I).

### Functional Requirements

**Setups**

- **REQ-SI-001**: When a user creates a setup with a name, the system shall store the setup
  and show it in the list of setups.
- **REQ-SI-002**: The system shall let the user list, open, rename and delete setups. Renaming
  and deleting are limited to setups the user owns, and each setup shows its owner (spec 006,
  REQ-OW-013, REQ-OW-021).
- **REQ-SI-003**: If a user creates or renames a setup with an empty name or a name longer
  than 100 characters, then the system shall refuse it and state the reason.
- **REQ-SI-004**: When a user confirms the deletion of a setup, the system shall remove the
  setup, its stored geometry file and all inputs entered for it, and shall keep all
  materials in the library.
- **REQ-SI-005**: The system shall keep setups, their geometry and all their inputs across
  restarts.
- **REQ-SI-006**: When a user duplicates a setup, the system shall create a new setup with
  a name the user can change (default: the original name followed by "copy", and by a
  number when a setup with that name exists) and with
  copies of the original's geometry, parts and part names, material assignments,
  fixations, prescribed movements, forces, contacts and mesh sizes, without the user
  uploading the geometry again.
- **REQ-SI-007**: After a setup has been duplicated, a change to or deletion of either the
  original or the copy shall not change the other.
- **REQ-SI-008**: If a user duplicates a setup whose geometry is "processing", then the
  system shall refuse the duplication and state that the geometry is still being
  processed.
- **REQ-SI-009**: When a user deletes a setup whose geometry is "processing", the system
  shall delete the setup without waiting for the processing to end, and shall keep no
  file and no part of that upload, including when the processing finishes afterwards.

**Geometry upload**

- **REQ-SI-010**: The system shall accept geometry files in STEP format (file extensions
  `.stp`, `.step`) and IGES format (`.igs`, `.iges`), regardless of upper or lower case of
  the extension.
- **REQ-SI-011**: If a user uploads a file whose extension is not a supported format, then
  the system shall reject the upload with a message naming the supported formats.
- **REQ-SI-012**: If the content of an uploaded file does not match the format given by its
  extension, then the system shall reject the upload with a message that the file is not a
  readable file of that format.
- **REQ-SI-013**: If an uploaded file is empty or larger than the configured size limit
  (default 50 MB), then the system shall reject the upload with a message stating the
  limit. The system shall stop receiving a file as soon as it exceeds the limit, so that
  it never stores more than the limit of one upload.
- **REQ-SI-014**: When a valid geometry file is uploaded, the system shall confirm the
  upload within 2 seconds of receiving the file, show the setup's geometry as "processing",
  and read the file in the background, outside the handling of the upload request.
- **REQ-SI-015**: When the background reading of a geometry file succeeds, the system shall
  store one part for each solid body in the file and show the setup's geometry as "ready";
  a group of surfaces that fully encloses a volume shall count as one solid body.
- **REQ-SI-028**: If a geometry file contains surfaces that belong to no solid body and do
  not fully enclose a volume, then the system shall fail the reading of the whole file
  with a message saying that some surfaces do not form a closed part, and shall not store
  only the parts that could be read.
- **REQ-SI-016**: If the background reading of a geometry file fails or finds no solid body,
  then the system shall show the setup's geometry as "failed" with a readable reason and
  shall keep the setup's previous geometry and inputs, if any.
- **REQ-SI-029**: If the background reading of a geometry file has not finished within the
  configured time limit after the upload (default 10 minutes), whether or not the reading
  has started, then the system shall show the setup's geometry as "failed" with the reason
  that processing did not finish in time, shall keep the setup's previous geometry and
  inputs, and shall let the user upload again.
- **REQ-SI-104**: While a setup has a failed upload (REQ-SI-016, REQ-SI-029) and still has
  a previous geometry, the input screens shall show the failure as a neutral note, not as
  an error, that names the file and the reason and says that the previous geometry is
  still in use. While the setup has no previous geometry, the failure stays an error.
- **REQ-SI-105**: When the user dismisses a failed upload, the system shall stop showing
  that failure, also after a reload, shall leave the setup's geometry, parts and inputs
  unchanged, and shall delete the failed upload's file.
- **REQ-SI-106**: If the user dismisses an upload of a setup while that upload is still
  being processed, then the system shall refuse with a message to wait until processing
  has finished, and shall leave the upload and the setup unchanged.
- **REQ-SI-107**: While an input other than the geometry file is being stored, the upload
  area shall stay as it is: the system shall show that a file is being sent only while a
  file is being sent.
- **REQ-SI-017**: The system shall treat uploaded files as untrusted data: it shall store
  them under a name it generates itself, shall use the original file name only as display
  text, and shall never execute content of an uploaded file.
- **REQ-SI-018**: When a user uploads a new geometry to a setup that already has a geometry,
  the system shall ask for confirmation, and when the new geometry is ready, shall replace
  the old parts and remove all material assignments, boundary conditions, loads, contacts
  and mesh sizes that referred to them.
- **REQ-SI-019**: The system shall show, for each setup, the original file name, format and
  upload time of its geometry.

**Parts and preview**

- **REQ-SI-020**: The system shall show for each part a display name, taken from the file
  where the file provides one, and its overall dimensions in mm.
- **REQ-SI-021**: If parts in a file have the same name or no name, then the system shall
  give each of them a distinct display name.
- **REQ-SI-022**: When a user renames a part, the system shall store the new name and show
  it everywhere the part appears.
- **REQ-SI-023**: If a user renames a part to an empty name, a name longer than 100
  characters or a name used by another part of the same setup, then the system shall refuse
  the rename and state the reason.
- **REQ-SI-024**: While a setup's geometry is "ready", the system shall show a 3D preview of
  all its parts that the user can rotate, move and zoom.
- **REQ-SI-025**: When a user selects a part in the part list, the system shall highlight
  that part in the 3D preview; when a user selects a part in the 3D preview, the system
  shall select it in the part list.
- **REQ-SI-026**: The 3D preview shall show the directions of the x, y and z axes of the
  model.
- **REQ-SI-027**: While a setup's geometry is not "ready", the system shall not offer
  inputs that refer to parts.

**Material library**

- **REQ-SI-030**: The system shall provide a material library that lists every material
  with its name, material model, parameter values and units.
- **REQ-SI-031**: The material library shall contain a predefined steel with the model
  linear elastic, Young's modulus 210000 MPa and density 7850 kg/m³.
- **REQ-SI-032**: The material library shall contain a predefined rubber of hardness
  50 Shore A with a hyperelastic model and density 1400 kg/m³.
- **REQ-SI-033**: The system shall let the user create a material by entering a name,
  choosing one of the material models linear elastic, Neo-Hooke, Mooney-Rivlin or Yeoh, and
  entering the density and every parameter that model requires.
- **REQ-SI-034**: If a user saves a material with a missing required parameter, a
  non-numeric value, a density or stiffness parameter that is not greater than zero (the
  second Mooney-Rivlin coefficient may be zero but not negative; the second and third Yeoh
  coefficients may be zero or negative), or a Poisson's ratio
  outside the range from 0 to below 0.5, then the system shall not save it
  and shall state the reason for each invalid field.
- **REQ-SI-035**: If a user saves a material with an empty name, a name longer than 100
  characters or a name already used in the library, then the system shall not save it and
  shall state the reason.
- **REQ-SI-036**: The system shall let the user edit and delete materials they own (spec 006,
  REQ-OW-020) and create a copy of any material.
- **REQ-SI-037**: The system shall not allow predefined materials to be edited or deleted.
- **REQ-SI-038**: When a user edits or deletes a material in the library, the system shall
  leave the material values of every existing assignment unchanged.
- **REQ-SI-039**: While the library material that an assignment was made from has been
  edited or deleted since the assignment, the system shall show a note on that assignment
  saying so.
- **REQ-SI-041**: Where the user creates or edits a Neo-Hooke material, the system shall
  offer to enter a Shore A hardness instead of the coefficients, and when the user enters a
  hardness, shall fill in the coefficients estimated from it by a fixed, documented formula
  and let the user change them before saving.
- **REQ-SI-042**: If a user enters a Shore A hardness that is not a number or is outside the
  range from 30 to 90, then the system shall not estimate coefficients and shall state the
  allowed range.
- **REQ-SI-043**: The system shall store the entered hardness with a material created from
  a Shore A hardness and shall show that material with the label "estimated from hardness"
  and the hardness value. A material whose estimated coefficients the user changed
  before saving is stored and shown without the hardness: the label says where the stored
  values come from.
- **REQ-SI-040**: The system shall show the unit next to every material parameter it
  displays or asks for.
- **REQ-SI-044**: Where the user chooses the material model Yeoh, the system shall ask for
  the coefficients C10, C20 and C30 in MPa and the bulk modulus K in MPa, and shall state
  next to the bulk modulus that a data sheet giving D1 instead has K = 2 / D1.
- **REQ-SI-108**: If the values of a Yeoh material meet one of the conditions below, then the
  system shall still save the material and shall show a warning that names the condition:
  in the material form while the values are entered, and with the material in the library.
  - The material loses its stiffness at larger strains: C30 is negative, or C20 is negative
    and C20² is not smaller than 3 · C10 · C30.
  - The bulk modulus is smaller than 100 times C10.

**Material assignment**

- **REQ-SI-045**: The system shall let the user assign one material from the library to each
  part of a setup, and a new assignment to a part shall replace the previous one.
- **REQ-SI-048**: When a user assigns a material to a part, the system shall store a copy of
  the material's name, model, density and parameter values with the assignment, and the
  setup shall use that copy.
- **REQ-SI-049**: Where the library material of an assignment has been edited since the
  assignment, the system shall let the user update the assignment to the current library
  values.
- **REQ-SI-046**: The system shall let the user remove the material assignment of a part.
- **REQ-SI-047**: The system shall show for each part of a setup the assigned material or
  that none is assigned.

**Boundary conditions and loads**

- **REQ-SI-050**: The system shall let the user fix a part in any combination of the x, y
  and z directions.
- **REQ-SI-051**: The system shall let the user give a part a prescribed movement, entered
  as a distance in mm and a direction along the model axes or as x, y and z components.
- **REQ-SI-052**: The system shall let the user put a force on a part, entered as a size in
  N and a direction along the model axes or as x, y and z components.
- **REQ-SI-053**: If a user enters a movement or force with a non-numeric value or with a
  direction of zero length, then the system shall not save it and shall state the reason.
- **REQ-SI-054**: If a user gives a part a prescribed movement in a direction in which the
  same part is fixed, or fixes a part in a direction in which it has a prescribed movement,
  then the system shall refuse the entry and name the conflict.
- **REQ-SI-055**: The system shall let the user change and remove fixations, prescribed
  movements and forces.
- **REQ-SI-056**: The system shall list all fixations, prescribed movements and forces of a
  setup with their part, directions, values and units.
- **REQ-SI-057**: While a part has a fixation or a prescribed movement, the system shall
  treat the part as "held stiff" and shall mark it as "held stiff", with an explanation,
  wherever the part is listed. A "held stiff" part keeps its shape and does not rotate. If
  it has a prescribed movement, it moves as a whole exactly by that movement, and a
  component of zero means that it does not move in that direction. If it has only a
  fixation, it does not move in the fixed directions and can move as a whole in the others.
- **REQ-SI-058**: A force on a part shall not make the part "held stiff".
- **REQ-SI-059**: A part shall have at most one fixation, one prescribed movement and one
  force; entering one again shall replace the earlier one.

**Interactions**

- **REQ-SI-060**: The system shall let the user define a contact between two different parts
  of a setup with a coefficient of friction.
- **REQ-SI-061**: If a user defines a contact with the same part on both sides, with a pair
  of parts that already has a contact, or with a coefficient of friction that is negative
  or non-numeric, then the system shall not save it and shall state the reason.
- **REQ-SI-062**: When a user saves a contact with a coefficient of friction above 1, the
  system shall save it and show a warning that the value is unusually high.
- **REQ-SI-063**: The system shall let the user change the coefficient of friction of a
  contact and remove a contact.
- **REQ-SI-064**: The system shall list all contacts of a setup with both part names and
  the coefficient of friction.

**Mesh size**

- **REQ-SI-070**: When a part is created, the system shall give it a default maximum mesh
  size derived from the part's dimensions.
- **REQ-SI-071**: The system shall let the user set the maximum mesh size of each part in
  mm.
- **REQ-SI-072**: If a user enters a maximum mesh size that is not a number, smaller than
  0.01 mm or larger than the largest dimension of the part, then the system shall not save
  it and shall state the reason, including the limit that was not met.
- **REQ-SI-073**: If the largest dimension of a part is smaller than 0.01 mm, then the
  readiness report shall contain a warning that names that part, says that it is smaller
  than the smallest mesh size and leads to the Mesh step (REQ-SI-087); the warning shall
  not stop the setup from being "ready".

**Readiness check**

- **REQ-SI-080**: When a user or another part of the platform asks for the readiness of a
  setup, the system shall report either "ready" or "not ready" together with a list of
  findings, each with a severity (blocking or warning), a readable message and the part or
  input it concerns.
- **REQ-SI-081**: The system shall report a setup as "ready" only if its geometry is
  "ready", no replacement geometry is still being processed, every part has a material
  (including parts that are "held stiff"), at least one part is fixed in at least one
  direction, at least one prescribed movement or force exists, and at least one part is not
  "held stiff".
- **REQ-SI-082**: If a setup fails a condition of REQ-SI-081, then the readiness report
  shall contain one blocking finding for each failed condition and, for missing materials,
  one for each part without a material. While a setup has no geometry that is "ready", the
  report shall contain only the finding for the missing geometry, because the other
  conditions cannot be met before the setup has parts.
- **REQ-SI-083**: If a setup has more than one part and no contact, then the readiness
  report shall contain a warning, and this warning shall not make the setup "not ready".
- **REQ-SI-084**: If a part of a setup has no fixation, no prescribed movement, no force
  and no contact, then the readiness report shall contain a warning naming that part.
- **REQ-SI-085**: The readiness check shall use only fixed, repeatable rules, so that the
  same setup always gives the same report.
- **REQ-SI-086**: The input screens shall show the readiness report of the open setup and
  shall update it after every saved change.
- **REQ-SI-087**: When a user selects a finding in the readiness report, the input screens
  shall take them to the place where that finding can be fixed.
- **REQ-SI-088**: If a part with a Neo-Hooke, Mooney-Rivlin or Yeoh material is "held stiff", then
  the readiness report shall contain a warning naming that part and saying that it will not
  deform.
- **REQ-SI-089**: If the material a part holds has a warning of REQ-SI-108, then the
  readiness report shall contain a warning that names the part and the material and states
  that warning; the warning shall not stop the setup from being "ready".

**Access and interface**

- **REQ-SI-090**: The system shall offer every operation of this feature (setups, geometry
  upload and status, parts, materials, assignments, boundary conditions, loads, contacts,
  mesh sizes, readiness) through the documented programming interface of the platform, and
  each shall appear in the machine-readable API description.
- **REQ-SI-091**: The input screens shall use only that documented interface.
- **REQ-SI-092**: If any input fails validation, then the system shall answer in the
  platform's standard error structure, listing each invalid field and the reason, and the
  input screens shall show each reason next to the field it concerns.
- **REQ-SI-109**: If saving in the material dialog is refused, then the dialog shall bring
  into view what explains the refusal: the message for the form and, where one is offered,
  its action (REQ-OW-038); without a message for the form, the first field that has a
  message.
- **REQ-SI-093**: The input screens shall guide the user through the inputs in the order
  geometry, materials, boundary conditions and loads, interactions, mesh size, readiness,
  and shall let the user move freely between these steps once the geometry is "ready".
- **REQ-SI-094**: When the user changes an input, the system shall store it without a
  separate "save setup" action, so that leaving or reloading the page does not lose
  confirmed inputs.
- **REQ-SI-095**: The input screens shall follow the accessibility and theme behaviour
  defined in spec 002, including operation by keyboard for everything except free rotation
  of the 3D preview, for which the part list is the keyboard alternative.
- **REQ-SI-096**: If two changes to the same setup, or a change and a deletion or
  duplication of it, arrive at the same time, then the system shall apply them one after
  the other, so that every rule of this specification holds for what is stored, and shall
  refuse the later one with the reason if it would break a rule or was made on an older
  version than the current one (spec 011, REQ-GR-053). Every requirement of this
  specification that changes or deletes an existing setup or material applies only to a
  change that names the current version of that item (spec 011, REQ-GR-050 to REQ-GR-052);
  creating, copying and duplicating need none (REQ-GR-054).

**Moving through a setup** (issue #54)

- **REQ-SI-097**: While a setup is open, the input screens shall show, at the end of the
  current step, a control that opens the previous step and a control that opens the next
  step, each named after the step it opens. The first step has no control for a previous
  step and the last step none for a next step.
- **REQ-SI-098**: While the user scrolls within a step, the controls of REQ-SI-097 shall
  stay visible.
- **REQ-SI-099**: While a setup's geometry is not "ready", the input screens shall show the
  control for the next step as not available and say that a geometry is needed first.
- **REQ-SI-100**: While a setup is open, the input screens shall show, beside the setup's
  name, a link that opens the list of setups.
- **REQ-SI-101**: While the readiness step shows a setup that is ready, the input screens
  shall offer one main action that opens the list of setups.
- **REQ-SI-102**: While the readiness step shows a setup that is not ready, the input
  screens shall offer one main action that opens the place where the first blocking finding
  can be fixed.
- **REQ-SI-103**: When a user opens a step with a control of REQ-SI-097, the input screens
  shall move the keyboard focus to the heading of that step.

### Key Entities

- **Setup**: One simulation the designer is preparing. Has a name, an owner (spec 006), at
  most one geometry, and all inputs below. Has a readiness state that is always derived from
  its current content.
- **Geometry**: The uploaded CAD file of a setup. Has the original file name, format, upload
  time, size and a processing state (`processing`, `ready`, `failed`) with a reason when
  failed. Owns the parts.
- **Part**: One solid body found in the geometry. Has a display name (renamable), overall
  dimensions, a shape for the 3D preview, a maximum mesh size and at most one material
  assignment. Is "held stiff" while it has a fixation or a prescribed movement (derived,
  not entered).
- **Material**: An entry in the material library, shared by all setups and readable by every
  user; only its owner may change it (spec 006). Has a name, a
  material model (linear elastic, Neo-Hooke, Mooney-Rivlin, Yeoh), a density, the parameters of
  its model with units, a flag saying whether it is predefined or user-created, and, when
  estimated from hardness, the Shore A hardness it was estimated from.
- **Material assignment**: Links one part to one material. Holds its own copy of the
  material's name, model, density and parameter values taken at the time of assignment, and
  remembers which library material it came from, so that later library changes can be
  shown and taken over on request.
- **Fixation**: States that a part cannot move in a chosen set of directions (x, y, z).
- **Prescribed movement**: States that a part is moved by a distance in a direction.
- **Force**: A load of a given size and direction on a part.
- **Contact**: An interaction between two different parts of a setup with a coefficient of
  friction. At most one per pair of parts.
- **Readiness report**: The result of the readiness check for a setup: overall state and a
  list of findings (severity, message, concerned part or input). Derived, not entered.

### Reference Case

The project partner's O-ring seal example (slides of 2026-11-30) is the reference case for this
feature's acceptance tests (Principle II). It is entered as follows:

| Input | Value |
|-------|-------|
| Geometry | `oring_assembly.step`, three parts, renamed to Housing, Seating, O-Ring |
| Material of Housing and Seating | Predefined steel: linear elastic, E = 210000 MPa, density 7850 kg/m³ |
| Material of O-Ring | Predefined rubber 50 Shore A: hyperelastic, density 1400 kg/m³ |
| Boundary condition | Seating fixed in x, y and z (held stiff) |
| Movement | Housing moves 4.0 mm in −y (held stiff); O-Ring is the part free to deform |
| Contacts | O-Ring to Housing and O-Ring to Seating, coefficient of friction 0.01 or 0.05 |
| Maximum mesh size | Seating 1.0 mm, Housing 0.4 mm, O-Ring 0.1 mm |

Expected outcome for this feature: every value can be entered and is stored exactly as
entered, and the setup is reported as "ready" with no blocking finding, for both friction
values. Comparing simulation results (mounting force curve, contact pressure) with
the project partner's reference results belongs to the simulation and results features.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A designer who has never used the platform enters the complete O-ring
  reference case, from creating the setup to seeing "ready for simulation", in under
  10 minutes without help.
- **SC-002**: The two provided STEP models (`oring_assembly.step`,
  `circular_model.stp`) and the provided IGES model `oring_assembly.iges` are
  accepted and each shows three parts; the provided `circular_model.igs` fails with the
  message that some surfaces do not form a closed part (REQ-SI-028); the two invalid
  provided files (the 699-byte `.stp` and the near-empty Parasolid file) are
  rejected with a readable message. 100% of these six cases behave as stated.
- **SC-003**: An upload is confirmed within 2 seconds of the file arriving, and the parts of
  each provided model file are shown within 60 seconds of upload when a worker is free.
- **SC-004**: 100% of invalid inputs covered by the requirements (wrong file, invalid
  material parameter, conflicting boundary condition, invalid contact, invalid mesh size)
  are refused with a message that names the field and the reason; none is stored.
- **SC-005**: For 100% of incomplete setups in the acceptance tests, the readiness report
  names every missing input, and for the complete reference case it reports "ready".
- **SC-006**: After restarting the platform and reloading the page, 100% of confirmed inputs
  of a setup are shown exactly as entered.
- **SC-007**: Selecting a part highlights it in the 3D preview in under 1 second for each
  provided model.
- **SC-008**: Every operation of this feature can be carried out without the input screens,
  using only the documented interface, and 100% of its operations appear in the API
  description.
- **SC-009**: Starting from the finished reference case, a designer creates the second
  friction variant (0.01 instead of 0.05) by duplicating the setup in under 1 minute.

## Assumptions

- **Parasolid is not supported in this feature.** The project partner also provided Parasolid
  (`.x_t`) files, but the same models are provided as STEP and IGES, and the planning phase
  must first check whether a reader exists whose licence allows commercial use. Until then,
  Parasolid files are rejected like any other unsupported format (REQ-SI-011).
- **STEP is the main format.** The provided STEP files each contain three solid bodies.
  The provided IGES files contain only surfaces, not solid bodies, and
  `circular_model.igs` contains fewer surfaces than its STEP counterpart, so an IGES
  upload yields parts only where its surfaces enclose a volume. Checked in the planning
  phase (research R2): the surfaces of `oring_assembly.iges` close into three parts;
  in `circular_model.igs` the surfaces of one part do not close, so that file is
  rejected as a whole rather than shown with a part missing.
- **Parameters of the predefined rubber are provisional.** The project partner's slides give only
  "50 Shore A, hyperelastic, 1400 kg/m³"; they announced a material property list but have
  not delivered it. Until it arrives, the predefined rubber uses a Neo-Hooke model with
  coefficients from the same hardness estimate as REQ-SI-041 at 50 Shore A, and carries the
  label "estimated from hardness". It is replaced when the project partner's list is available.
- **The hardness estimate is a published rule of thumb**, not a measurement. The formula
  and its valid range (assumed 30 to 90 Shore A) are fixed in the planning phase with a
  cited source, and rubber is treated as nearly incompressible. It is a fixed calculation,
  not an AI feature.
- **Poisson's ratio of the predefined steel is 0.3**, the usual value for steel; the slides
  give only Young's modulus and density.
- **Units are fixed**: lengths in mm, forces in N, stiffness and pressure in MPa, density in
  kg/m³, as used in the project partner's slides. Geometry files are read in the unit they declare
  and shown in mm. A unit switch is out of scope.
- **Ownership** (replaced by spec 006): every signed-in user sees all setups and all
  materials, but only the owner may change or delete a setup or a user-created material.
  Sign-in is defined in spec 004.
- **A setup stands alone.** Grouping setups into projects is left to a later projects
  feature; nothing here prevents it.
- **Whole parts only**: boundary conditions, loads and contacts refer to whole parts
  (clarified 2026-12-01). Selecting faces or edges, and restricting a contact to certain
  surfaces, is out of scope. A fixed or moved part is "held stiff" (clarified 2026-12-01;
  defined in REQ-SI-057 and REQ-SI-059), which fits the reference case because steel is far stiffer than the rubber. How a
  whole-part contact or force is translated for the solver is decided in the simulation
  feature.
- **Movement and load are applied once, increasing steadily** from zero to the entered
  value. Time curves, several steps and other load types (pressure, temperature) are out of
  scope.
- **The mesh sizes from the reference case are entered as one value per part.** The slides
  give two values for some parts (in-plane and circumferential); direction-dependent mesh
  sizes are out of scope, and the smaller value is used in the reference case.
- **The 3D preview is for identifying parts only.** Showing the mesh, results, sections or
  measurements is out of scope.
- **Out of scope**: generating the mesh, running the simulation, generating solver input,
  solver integration, result visualisation and reports, AI assistance, in-app CAD modelling,
  automatic or manual use of symmetries, importing or exporting materials or setups.
  *Amended by spec 010 (REQ-RN-064):* the mesh (spec 009) and the simulation (spec 010) use
  a sector model with symmetry planes for setups whose parts are bodies of revolution about
  one common axis. A tilted assembly, a face or axial seal and a half model stay out of
  scope.
- **Dependencies**: the job queue, error structure, API description and module layout of
  spec 001, and the app shell, theme and accessibility baseline of spec 002.
