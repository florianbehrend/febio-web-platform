# Feature Specification: Frontend Foundation & Theming

**Feature Branch**: `001-frontend-foundation`

**Created**: 2026-11-27

**Status**: Draft

**Input**: User description: "Frontend foundation & theming: a TypeScript web frontend (in its own frontend/ subfolder) that gives the FEBio web platform a unified, consistent look. Users (product designers at the project partner, not simulation experts) get a light and a dark theme: on first visit the app follows the OS colour-scheme preference; the user can choose light, dark or system and the choice applies immediately to all UI and is restored on return. Both themes meet WCAG 2.1 AA contrast. Any app URL opened directly or reloaded loads that route. Non-functional: one single source of truth for colours, typography, spacing and icons so all future screens look the same; the frontend runs in Docker; lint, type checks and >=70% test coverage are enforced. Out of scope: page/site structure, navigation, real feature screens, backend integration."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Comfortable theme out of the box (Priority: P1)

A product designer opens the platform for the first time. Their computer is set to dark mode, so the platform appears in a dark theme without the designer doing anything. A colleague whose computer uses light mode sees the light theme.

**Why this priority**: The first impression and day-to-day reading comfort depend on it, and every later screen inherits the theme. It is the smallest slice that proves the shared look works.

**Independent Test**: Open the app in a browser with the OS colour scheme set to dark, then to light, with no saved preference; check which theme is shown.

**Acceptance Scenarios**:

1. **Given** no saved theme preference and an OS set to dark mode, **When** the user opens the app, **Then** the dark theme is shown.
2. **Given** no saved theme preference and an OS set to light mode, **When** the user opens the app, **Then** the light theme is shown.
3. **Given** no saved preference and the app is open, **When** the user changes the OS colour scheme, **Then** the app switches to the matching theme without a reload.

---

### User Story 2 - Choose and keep a theme (Priority: P2)

A designer prefers the light theme even though their OS is set to dark. They pick "Light" in the theme control; the whole interface switches immediately. The next day they open the platform again and it is still light. Later they pick "System" and the app follows the OS again.

**Why this priority**: Users need control over their reading environment, but the automatic default (P1) already gives a good experience for most.

**Independent Test**: Choose each of light, dark and system in the theme control, check that the interface changes at once, then close and reopen the app and check the choice is kept.

**Acceptance Scenarios**:

1. **Given** the app shows the dark theme, **When** the user selects "Light", **Then** every visible element switches to the light theme immediately, without a page reload.
2. **Given** the user selected "Light", **When** they close and reopen the app in the same browser, **Then** the light theme is shown regardless of the OS setting.
3. **Given** the user selected "Dark" earlier, **When** they select "System", **Then** the app follows the OS colour scheme again, now and on later visits.
4. **Given** any theme is active, **When** the user looks at the theme control, **Then** it shows which option (light, dark or system) is currently selected.

---

### User Story 3 - Bookmarks and reloads work (Priority: P3)

A designer bookmarks or shares a link to a specific page of the platform, or presses reload. The app opens at that same page instead of showing an error.

**Why this priority**: Needed as soon as real pages exist; this foundation makes sure the delivered app supports it from the start.

**Independent Test**: With the app running in its delivered (container) form, open an app URL other than the start page directly in a new tab and reload it.

**Acceptance Scenarios**:

1. **Given** the deployed app, **When** the user opens an app URL that is not the start page directly, **Then** the app loads and shows that route (or the app's own "not found" view for unknown routes), never a server error page.
2. **Given** the user is on any app route, **When** they reload the page, **Then** the same route is shown again.

---

### User Story 4 - Every screen looks the same (Priority: P2, developer-facing)

A team member (or coding agent) builds a new screen. They use the shared colours, fonts, spacing and icons and the screen automatically matches the rest of the platform in both themes. If they hard-code a colour, the automated checks flag it.

**Why this priority**: Five people and several agents will build screens in parallel; without one shared source the look drifts quickly.

**Independent Test**: Add a sample screen using only the shared building blocks and check that it matches in both themes; add a hard-coded colour and check that the automated checks fail.

**Acceptance Scenarios**:

1. **Given** the shared design definitions, **When** a brand colour is changed in that one place, **Then** every screen that uses it shows the new colour in both themes with no other change.
2. **Given** a style that uses a literal colour value outside the shared definitions, **When** the automated checks run, **Then** they report a failure.

### Edge Cases

- The browser blocks local storage (e.g. strict privacy mode): the theme control still works for the current visit; the app falls back to following the OS on the next visit.
- A stored theme value is invalid or from an older version: the app ignores it and uses "System".
- The OS or browser does not report a colour-scheme preference: the app uses the light theme.
- Page load: the app must not show a visible flash of the wrong theme before the correct one is applied.
- The user changes the theme in one browser tab while another tab is open: the other tab picks up the new choice at the latest on its next load.

## Requirements *(mandatory)*

Requirements use EARS notation. Each has a unique REQ-ID that commits, tests and pull requests reference (Constitution Principle I).

### Functional Requirements

- **REQ-FE-001**: When the app starts and no theme preference is saved, the app shall show the theme (light or dark) that matches the operating system's colour-scheme preference.
- **REQ-FE-002**: While the theme preference is "System", when the operating system's colour-scheme preference changes, the app shall switch to the matching theme without a page reload.
- **REQ-FE-003**: The app shall provide a theme control that offers exactly three options: Light, Dark and System, and that shows the currently selected option.
- **REQ-FE-004**: When the user selects a theme option, the app shall apply the resulting theme to all visible interface elements without a page reload.
- **REQ-FE-005**: When the user selects a theme option, the app shall save that choice in the user's browser.
- **REQ-FE-006**: When the app starts and a valid theme preference is saved, the app shall apply the saved preference.
- **REQ-FE-007**: If a saved theme preference is missing, unreadable or invalid, then the app shall treat the preference as "System".
- **REQ-FE-008**: If the operating system reports no colour-scheme preference, then the app shall resolve "System" to the light theme.
- **REQ-FE-009**: When the app starts, the app shall apply the resolved theme before the first content is displayed, so that no flash of the other theme is visible.
- **REQ-FE-010**: When a user opens or reloads any app URL, the delivered app shall load and show the route for that URL (or the app's not-found view for unknown routes), not a server error.

### Non-Functional Requirements

- **REQ-FE-011**: The app shall meet WCAG 2.1 AA colour-contrast ratios (4.5:1 for normal text, 3:1 for large text and for interface components and focus indicators) in both the light and the dark theme.
- **REQ-FE-012**: The app shall define colours, typography, spacing scale, corner radii and the icon set in a single shared place; all screens shall take these values from there.
- **REQ-FE-013**: If any style outside the shared design definitions uses a literal colour value, then the automated quality checks shall fail.
- **REQ-FE-014**: The app shall use one icon set and one primary typeface family throughout, plus at most one monospaced typeface for numbers, identifiers and logs.
- **REQ-FE-015**: The app shall load all fonts and icons from its own delivery, without requests to third-party font or icon services.
- **REQ-FE-016**: The frontend shall be buildable and runnable as a self-contained container image (Constitution: everything runs in Docker).
- **REQ-FE-017**: The frontend's automated quality checks shall cover linting, static type checking, formatting and unit tests, and shall fail when line, branch, function or statement test coverage drops below 70 %.
- **REQ-FE-018**: The frontend shall live in its own top-level `frontend/` folder of the repository, separate from backend code.
- **REQ-FE-019**: The app shall work, and shall meet REQ-FE-011, in the latest two versions of Chrome, Edge, Firefox and Safari.
- **REQ-FE-020**: The app shall take the colours and corner radii of its controls from the shared design definitions (REQ-FE-012) in every supported browser (REQ-FE-019), and shall not use controls of which the browser draws a part outside the theme, such as the option list of a native `<select>`. Dialogs of the operating system, such as the file chooser, are exempt.

### Key Entities

- **Theme preference**: the user's choice of Light, Dark or System; stored per browser; default System.
- **Resolved theme**: the theme actually shown (light or dark), derived from the preference and, for System, the OS setting.
- **Design definitions**: the single shared set of colours (per theme), typography, spacing scale, radii and icon set that all screens use.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In 100 % of first visits with no saved preference, the shown theme matches the OS colour scheme.
- **SC-002**: After choosing a theme, the whole interface shows the new theme in under 200 ms, perceived as instant, without reload.
- **SC-003**: A saved theme choice is restored on 100 % of return visits in the same browser (where browser storage is allowed).
- **SC-004**: An automated accessibility check reports zero colour-contrast violations in both themes on every page of the app.
- **SC-005**: 100 % of directly opened or reloaded app URLs load the app instead of a server error.
- **SC-006**: Changing a brand colour requires editing exactly one place, and the change appears on every screen in both themes.
- **SC-007**: The automated quality checks pass on the delivered foundation, with test coverage at or above 70 %.
- **SC-008**: The end-to-end and accessibility tests pass in Chromium on every pull request; after a push to `main` the tests tagged `@cross-browser` also pass in Firefox and WebKit, and the weekly run passes all tests in all three (REQ-FE-019). A fault that only Firefox or WebKit shows is therefore found after the merge, not in the pull request.
- **SC-009**: The automated quality checks reject the native controls listed in the design-tokens contract, and find none in the app (REQ-FE-020).

## Assumptions

- Users are product designers on desktop computers with a supported browser (REQ-FE-019); phone layouts are not a goal for this foundation, but nothing should prevent them later.
- REQ-FE-019 is tested with the browser builds that come with Playwright, one version each: Chromium stands in for Chrome and Edge, which share its engine, and WebKit stands in for Safari. A fault seen only in a real supported browser is still a fault against REQ-FE-019. "Work" does not mean "look identical": fonts, scrollbars and autofill differ slightly between browsers.
- "Saved in the browser" means per browser and device; there is no user account yet, so preferences do not follow a user across devices.
- The theme control's placement is temporary; it will move into the app's navigation once page structure is specified.
- A small temporary demo view showing common interface elements (button, input, card, status tag, theme control) is acceptable to verify the theme, and will be replaced by real screens.
- Brand colours: no official brand guideline of the project partner is required for this foundation; a neutral, professional palette is chosen and can be changed later in one place (REQ-FE-012).
- Constitution constraints apply: frontend in TypeScript, frameworks chosen in the plan phase and documented as an ADR, only open-source dependencies whose licences allow commercial use.
- Out of scope: page/site structure, navigation, real feature screens, authentication, backend/API integration, CI pipeline setup (the checks must be runnable locally; wiring them into CI is a separate change).
