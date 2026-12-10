# Feature Specification: Design Language

**Feature Branch**: `053-design-language`

**Created**: 2026-12-08

**Status**: Approved (spec and look, SC-004: project owner in the review of pull request 72, 2026-12-10)

**Input**: User description: "Issue 53 design language: give the app its own look instead of stock Angular Material. Light: teal with a honey accent used only for 'the selected part'; a left sidebar with the app name in a deep teal block and an isometric cube mark; a faint isometric triangle grid as the page background; every text area on a surface, never directly on the background; solid cards; the selected part on every step marked only by an outline that matches the selected part in the 3D view; one accent for navigation; calmer hierarchy; smaller radii; square-ish dropdown panels. Dark: slate, pale teal text, deep teal filled buttons with white text, a muted slate-teal name block. The Back/Next bar is the bottom edge of the step card."

The look was chosen over several rounds of mockups shown on the real screens (issue 53). This
spec records the result so that it can be built, checked and kept.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - The app looks like our own tool (Priority: P1)

A product designer opens the platform. Instead of a stock component-library look, they see a
calm, distinctive tool: navigation in a sidebar on the left, the app's name and a small cube
mark at the top of it, content on clean cards over a faint isometric grid, teal as the one
action colour.

**Why this priority**: This is the point of issue 53. Every later screen inherits it.

**Independent Test**: Open the setups list, a setup workspace and the material library in the
light and in the dark theme; compare them with the chosen look (palette below, mockups in the
pull request).

**Acceptance Scenarios**:

1. **Given** a signed-in user, **When** any page of the app is shown, **Then** the main
   navigation is a sidebar on the left with the app name and cube mark at its top.
2. **Given** any page, **When** it is shown, **Then** the page background is the isometric
   grid and every piece of text sits on a card or on the sidebar, not on the grid.
3. **Given** the light theme, **When** the user switches to dark (or the OS does), **Then**
   every surface, text and accent changes to its dark value without a reload.

---

### User Story 2 - I always see which part I am working on (Priority: P1)

While a designer works through the setup steps, the part they have selected is marked the
same way on every step and in the 3D view: a honey-coloured outline around its card or row,
and the same honey colour on the part in the 3D view. Nothing else in the app uses honey.

**Why this priority**: The steps are the core of the product. A selection that looks
different on each step, or is lost behind a typing-focus ring, makes users lose their place.

**Independent Test**: Select a part on the geometry, materials, loads, interactions and mesh
steps; check the outline and the 3D colour in both themes.

**Acceptance Scenarios**:

1. **Given** a part is selected, **When** any step that lists parts is shown, **Then** that
   part's card or row has the honey outline and no other card or row has it.
2. **Given** a part is selected, **When** the 3D view is shown, **Then** that part is drawn
   in the selected-part colour of the current theme.
3. **Given** the user is typing in a field of the selected part, **When** the field has
   focus, **Then** the field shows the teal focus ring and the part keeps its honey outline.

---

### User Story 3 - Calm to look at for a whole working day (Priority: P2)

The interface does not strain the eyes: one accent colour, clear headings, quiet secondary
controls, solid cards with a clear edge, and in dark mode no neon-bright colours.

**Why this priority**: Users spend hours in the setup workspace; the first mockups were
judged "strenuous" until hierarchy, accents and controls were calmed down.

**Independent Test**: Review the setup workspace and library in both themes against the
requirements below (one accent, heading weights, control style).

**Acceptance Scenarios**:

1. **Given** any page, **When** it is shown, **Then** the current navigation item and the
   current step tab are marked in teal only.
2. **Given** the dark theme, **When** any page is shown, **Then** links, tabs and buttons use
   the pale teal and deep teal of the dark palette, not a bright cyan.

---

### Edge Cases

- No part is selected: no card, row or 3D part shows the honey colour.
- The window is narrow (preview above the panel): the cards still cover all text; the Back
  and Next buttons may wrap onto two lines inside the step card.
- The window is narrower than a tablet (for example a 375 px phone): the sidebar becomes a
  bar across the top and the page keeps the full width (REQ-DL-022).
- A long page scrolls: the Back/Next bar stays at the bottom edge of the step card and the
  content scrolls behind it without showing through.
- The theme is "System" and the OS switches while the app is open: the grid, the sidebar and
  the 3D colours follow without a reload.
- The browser cannot show the background grid: the plain page background colour remains and
  every requirement on text and surfaces still holds.

## Requirements *(mandatory)*

Requirement IDs use the prefix `REQ-DL` (design language). Requirements are written in EARS
notation. The colour values are in the palette table below; they are part of the requirement.

### Functional Requirements

**Layout and surfaces**

- **REQ-DL-001**: While a user is signed in, the app shall show the main navigation as a
  sidebar on the left edge of the window, with the app name and the cube mark at its top.
- **REQ-DL-002**: The app shall show the app name in the sidebar inside a name block filled
  with the name-block colour of the current theme.
- **REQ-DL-003**: The app shall fill the page background with a repeating isometric triangle
  grid whose three line directions meet in common points.
- **REQ-DL-004**: The app shall show every piece of text on a surface (a card, a dialog, a
  menu or the sidebar), never directly on the page background.
- **REQ-DL-005**: The app shall draw cards as opaque surfaces with a one-pixel edge line and a
  soft shadow.
- **REQ-DL-006**: When the setup workspace is shown, the app shall show the setup title, the
  readiness chip and the step tabs together on one card, and the content of the current step
  on a second card.
- **REQ-DL-007**: When the setup workspace is shown, the app shall show the Back and Next
  buttons as the bottom edge of the step card, staying visible at the bottom of the window
  while the step content scrolls.

**Selection and accents**

- **REQ-DL-008**: While a part is selected, the app shall mark that part's card or row on
  every step that lists parts with an outline in the selected-part outline colour, and with
  no other change of its background.
- **REQ-DL-009**: While a part is selected, the 3D view shall draw that part in the
  selected-part 3D colour of the current theme.
- **REQ-DL-010**: The app shall use the honey colours only to mark the selected part.
- **REQ-DL-011**: When a field has keyboard or pointer focus, the app shall show the focus
  ring in the primary (teal) colour, also inside the selected part's card.
- **REQ-DL-012**: The app shall mark the current navigation item and the current step tab in
  the primary (teal) colour only.
- **REQ-DL-021**: When the app shows a warning icon or warning text, it shall use the warning
  colour, whose hue differs clearly from the honey colours (review of pull request 72).

**Type, shape and controls**

- **REQ-DL-013**: The app shall show page and section headings at semi-bold weight (600).
- **REQ-DL-014**: The app shall use these corner radii: small 6 px (fields and menus),
  medium 10 px (cards), large 12 px (dialogs), and 8 px for buttons.
- **REQ-DL-015**: The app shall show the option list of a dropdown as a plain list with
  square corners, taken from the theme's shape tokens (issue 53, comment on #63).
- **REQ-DL-016**: The app shall show secondary (text and outlined) buttons in the muted text
  colour and a quiet outline, and filled buttons in the primary button colour.

**Narrow windows**

- **REQ-DL-022**: While the window is narrower than 720 px, the app shall show the sidebar as
  a bar across the top of the window, and the page shall use the full window width without
  horizontal scrolling (review of pull request 72).

**Themes**

- **REQ-DL-017**: When the theme changes, the app shall apply the palette of the new theme to
  every surface, text, accent, the background grid and the 3D view without a page reload.

### Non-Functional Requirements

- **REQ-DL-018**: Every text and interface-component colour pair of the palette shall meet
  REQ-FE-011 (4.5:1 for text, 3:1 for interface components and the selected-part outline
  against the card colour) in both themes.
- **REQ-DL-019**: All colour values of the design language shall be defined in the shared
  theme definitions (REQ-FE-012, REQ-FE-013); screens take them from there.
- **REQ-DL-020**: The design language shall use only the existing self-hosted typeface and
  icon set (REQ-FE-014, REQ-FE-015); the cube mark and the background grid shall be delivered
  with the app.

### Palette

| Role | Light | Dark |
|---|---|---|
| Page background | `#f3f7f7` | `#11181a` |
| Background grid lines | `#e0eaea` | `#1f2a2d` |
| Card surface | `#ffffff` | `#1a2326` |
| Card edge line | `#d9e4e4` | `#2a3639` |
| Sidebar | `#ffffff` | `#141c1e` |
| Name block / name text | `#0f4a4f` / `#ffffff` | `#1f3a3c` / `#ffffff` |
| Text | `#172022` | `#e4ecec` |
| Muted text | `#4a585b` | `#9fb0b2` |
| Primary: links, tabs, current item, focus | `#00727a` | `#a3cfcb` |
| Filled button / its text | `#00727a` / `#ffffff` | `#2b6f73` / `#ffffff` |
| Current navigation item fill | `#e3f1f1` | `#1e3537` |
| Selected-part outline | `#c08410` | `#c4a066` |
| Selected part in the 3D view | `#d9940f` | `#d9a440` |
| Warning icon and text | `#005cbb` | `#abc7ff` |
| Cube mark | `#f3c15f` top, `#00727a` and `#159aa0` sides | same |

### Key Entities

- **Design token**: a named value (colour, radius, shadow) with one value per theme, defined
  once and used by every screen.
- **Selected part**: the part the user picked in the current setup; shared by the step list
  and the 3D view.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On every page of the app, in both themes, no text is placed directly on the page
  background (checked on all screens listed in the pull request).
- **SC-002**: 100 % of the palette's text and component pairs meet the contrast ratios of
  REQ-FE-011 (checked automatically).
- **SC-003**: On all five steps that list parts, the selected part is marked the same way, and
  no other element uses the honey colours.
- **SC-004**: A human reviewer has looked at the light and the dark theme on the setups list,
  a setup workspace (all steps) and the material library, and approved the look in the pull
  request.
- **SC-005**: No literal colour is used outside the shared theme definitions (the automated
  style check passes).

## Assumptions

- The look is the one chosen in the issue 53 mockup rounds (light "K5" with the 1.5× grid,
  dark "D1 Slate" with the pale teal, muted name block and straw outline).
- The typeface stays Inter (already self-hosted); no new fonts or icon sets are added.
- The sign-in and change-password pages already show their content on a card; they get the
  new colours and background but no new layout.
- Mobile layouts beyond the existing narrow-window behaviour and REQ-DL-022 are out of scope.
- The cube mark is a brand mark, not an icon; the "no inline SVG icons" rule of the
  design-tokens contract does not apply to it, and the contract is updated to say so.
