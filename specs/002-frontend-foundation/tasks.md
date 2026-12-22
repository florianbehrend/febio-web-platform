---
description: "Task list for Frontend Foundation & Theming"
---

# Tasks: Frontend Foundation & Theming

**Input**: Design documents from `specs/002-frontend-foundation/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: REQUIRED. Constitution Principle II is test-first. Each story's tests are written and seen failing before its implementation. Test titles carry the REQ-IDs they cover.

**Organization**: Tasks are grouped by user story. All paths are relative to the repository root.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: US1–US4 from spec.md

---

## Phase 1: Setup (Shared Infrastructure)

- [X] T001 Generate the Angular 22 workspace in `frontend/` with `npx @angular/cli@22 new frontend --style=scss --routing --ssr=false --skip-git` (zoneless, standalone, Vitest defaults)
- [X] T002 Add Angular Material with `ng add @angular/material` in `frontend/`; remove any generated prebuilt-theme reference from `frontend/angular.json` (the theme comes from `src/styles/_theme.scss`)
- [X] T003 [P] Add self-hosted fonts and icons to `frontend/package.json`: `@fontsource-variable/inter`, `@fontsource/jetbrains-mono`, `material-symbols`
- [X] T004 [P] Add ESLint with `ng add angular-eslint`, then add `eslint-config-prettier` to `frontend/eslint.config.js`
- [X] T005 [P] Add Prettier config `frontend/.prettierrc` and `frontend/.prettierignore` (single quotes, 100 columns)
- [X] T006 [P] Add Stylelint config `frontend/.stylelintrc.json` (`stylelint-config-standard-scss`; `color-no-hex`, `color-named: never`, `function-disallowed-list` for rgb/rgba/hsl/hsla/hwb/lab/lch/oklab/oklch; override disabling these only for `src/styles/_theme*.scss`) (REQ-FE-013)
- [X] T007 Add `.nvmrc` (26) and `engines` to `frontend/`, and npm scripts in `frontend/package.json`: `lint`, `lint:styles`, `format`, `format:check`, `typecheck`, `test`, `test:ci`, `e2e`, `check`
- [X] T008 Configure coverage (v8) with thresholds of 70 for statements, branches, functions and lines in `frontend/vitest-base.config.mts`, wired via `runnerConfig` in `frontend/angular.json` (REQ-FE-017)
- [X] T009 [P] Add Playwright (`@playwright/test`, `@axe-core/playwright`) with `frontend/playwright.config.ts` serving the production build with SPA fallback on a fixed port; e2e files in `frontend/e2e/`

---

## Phase 2: Foundational (Blocking Prerequisites)

- [X] T010 Create `frontend/src/styles/_theme.scss`: `mat.theme()` with `theme-type: color-scheme`, `mat.$azure-palette` primary, `mat.$blue-palette` tertiary, Inter typography, density 0; `html { color-scheme: light dark }`, `html.theme-light { color-scheme: light }`, `html.theme-dark { color-scheme: dark }` (contracts/theme-preference.md)
- [X] T011 [P] Create `frontend/src/styles/_tokens.scss` (`--app-space-0…8` on a 4 px base, `--app-layout-max-width`, `--app-z-*`) and `frontend/src/styles/_typography.scss` (`--app-font-mono`)
- [X] T012 [P] Create `frontend/src/styles/_base.scss` (body uses `--mat-sys-surface` / `--mat-sys-on-surface` and `--mat-sys-body-medium`; margin reset)
- [X] T013 Wire `frontend/src/styles.scss`: import the fonts, `material-symbols/outlined.css`, and the partials; register `material-symbols-outlined` as the default `MatIconRegistry` font set in `frontend/src/app/app.config.ts` (REQ-FE-014, REQ-FE-015)
- [X] T014 Create `frontend/src/app/core/theme/theme-preference.ts`: types `ThemePreference = 'light' | 'dark' | 'system'` and `ResolvedTheme`, `THEME_STORAGE_KEY = 'febio.theme-preference'`, and pure functions `parsePreference(raw: unknown): ThemePreference` ("Any other or unreadable stored value → 'system'") and `resolveTheme(pref, osPrefersDark): ResolvedTheme`

---

## Phase 3: User Story 1 - Comfortable theme out of the box (P1) 🎯 MVP

**Goal**: With no saved preference, the app shows the OS theme and follows OS changes live.

**Independent Test**: Playwright `colorScheme` dark/light/no-preference emulation on `/`.

### Tests (write first, must fail)

- [X] T015 [P] [US1] Unit tests for `parsePreference` / `resolveTheme` in `frontend/src/app/core/theme/theme-preference.spec.ts` (REQ-FE-001, REQ-FE-007, REQ-FE-008)
- [X] T016 [P] [US1] `ThemeService` tests in `frontend/src/app/core/theme/theme.service.spec.ts`: default `system`; `resolvedTheme` follows a mocked `matchMedia` and its change events; no `<html>` theme class for system (REQ-FE-001, REQ-FE-002)
- [X] T017 [P] [US1] Playwright `frontend/e2e/theme.spec.ts`, US1 block: dark OS → dark; light OS → light; no preference → light; emulated OS change switches without reload (REQ-FE-001, REQ-FE-002, REQ-FE-008)

### Implementation

- [X] T018 [US1] Implement `ThemeService` (signals `preference`, `resolvedTheme`; matchMedia listener) in `frontend/src/app/core/theme/theme.service.ts`
- [X] T019 [US1] Create the temporary demo view `frontend/src/app/pages/theme-demo/theme-demo.ts` (+ html/scss, Material button, form field, card, chip, icons; token-only styles) and route `''` in `frontend/src/app/app.routes.ts`; replace the CLI placeholder in `frontend/src/app/app.html`

---

## Phase 4: User Story 2 - Choose and keep a theme (P2)

**Goal**: A Light/Dark/System control that applies instantly, persists, and is restored without a flash.

**Independent Test**: Select each option, reload, and check the class and the visuals.

### Tests (write first, must fail)

- [X] T020 [P] [US2] Extend `theme.service.spec.ts`: `setPreference` sets exactly one of `theme-light`/`theme-dark` (or none for system) and writes `localStorage['febio.theme-preference']`; restores a saved value; invalid value → system; `localStorage` throwing → works in memory; `storage` event updates the preference (REQ-FE-004…007)
- [X] T021 [P] [US2] `ThemeToggle` tests in `frontend/src/app/core/theme/theme-toggle/theme-toggle.spec.ts`: exactly three options Light/Dark/System, current one selected, `aria-label="Colour theme"`, selecting calls `setPreference` (REQ-FE-003, REQ-FE-004)
- [X] T022 [P] [US2] Playwright `theme.spec.ts`, US2 block: select Light on a dark OS → light without reload; reload keeps it; select System → follows OS; with a stored `dark`, the `<html>` class is present at `DOMContentLoaded` before bootstrap (REQ-FE-003…006, REQ-FE-009)

### Implementation

- [X] T023 [US2] Add persistence, `setPreference` and the `storage` listener to `frontend/src/app/core/theme/theme.service.ts`
- [X] T024 [US2] Implement `ThemeToggle` (`mat-button-toggle-group` with icons `light_mode`/`dark_mode`/`contrast`) in `frontend/src/app/core/theme/theme-toggle/theme-toggle.ts` and place it in the app shell `frontend/src/app/app.html`
- [X] T025 [US2] Add the inline pre-paint script to `frontend/src/index.html` (reads `febio.theme-preference`, sets `theme-light`/`theme-dark`, try/catch for blocked storage) (REQ-FE-009)

---

## Phase 5: User Story 4 - Every screen looks the same (P2)

**Goal**: One source for design values; hard-coded colours fail the checks; contrast is AA in both themes.

**Independent Test**: `npm run lint:styles` fails on a literal colour; the axe contrast run reports zero violations.

- [X] T026 [P] [US4] Playwright `frontend/e2e/a11y-contrast.spec.ts`: axe `color-contrast` (wcag2aa) on `/` and the not-found route, in light and dark, zero violations (REQ-FE-011)
- [X] T027 [P] [US4] Stylelint negative test: fixture `frontend/stylelint-fixtures/bad-color.scss` plus `frontend/scripts/check-stylelint-rule.mjs`, which asserts that Stylelint reports `color-no-hex` for it; added to `npm run check` (REQ-FE-013)
- [X] T028 [US4] Tune tokens/overrides in `frontend/src/styles/_theme.scss` until T026 passes; document the styling rules in `frontend/README.md`, linking `specs/002-frontend-foundation/contracts/design-tokens.md` (REQ-FE-012, REQ-FE-014)

---

## Phase 6: User Story 3 - Bookmarks and reloads work (P3)

**Goal**: Any URL opens the app; unknown routes show the not-found view.

**Independent Test**: Open `/does/not/exist` directly against the served build and the container.

- [X] T029 [P] [US3] Not-found component test in `frontend/src/app/pages/not-found/not-found.spec.ts` (heading, link back to start)
- [X] T030 [P] [US3] Playwright `frontend/e2e/routing.spec.ts`: direct open of `/does/not/exist` → status 200 and the not-found view; reload of `/` keeps the route (REQ-FE-010)
- [X] T031 [US3] Implement `frontend/src/app/pages/not-found/not-found.ts` and route `'**'` in `frontend/src/app/app.routes.ts`
- [X] T032 [US3] Add `frontend/Dockerfile` (node:26-alpine build → nginxinc/nginx-unprivileged:alpine, port 8080), `frontend/nginx.conf` (`try_files $uri $uri/ /index.html`; immutable cache for hashed assets; no-cache for index.html) and `frontend/.dockerignore` (REQ-FE-010, REQ-FE-016)

---

## Phase 7: Polish & Cross-Cutting

- [X] T033 [P] Update the app shell test `frontend/src/app/app.spec.ts` (renders the toggle and the router outlet)
- [X] T034 Run `npm run check` and `npm run e2e` in `frontend/`; fix everything; coverage ≥ 70 % (REQ-FE-017)
- [X] T035 Build and run the Docker image per quickstart #9 and check the deep link on :8080
- [X] T036 [P] Finish `frontend/README.md` (run/test/build/docker), set ADR `docs/adr/0001-frontend-angular-material.md` to Accepted, and add root `.gitignore` entries for `frontend` build output where the CLI's own `.gitignore` does not cover them

---

## Phase 8: Supported browsers and themed controls (issue #64)

- [X] T037 Make the supported browsers and the themed controls requirements in `spec.md` (REQ-FE-019, REQ-FE-020) and name them in `contracts/design-tokens.md`. The tests already run in Chromium, Firefox and WebKit (issue #65)
- [X] T038 Self-test first: `frontend/scripts/check-eslint-rule.mjs` with the fixtures `bad-native-controls.html` and `good-controls.html` in `frontend/eslint-fixtures/`, for template files and inline templates (REQ-FE-020)
- [X] T039 ESLint rule in `frontend/eslint.config.js` that rejects native controls drawn by the browser (REQ-FE-020)

---

## Dependencies & Execution Order

- Setup (T001–T009) → Foundational (T010–T014) → US1 → US2 → US4 / US3 (US4 and US3 are independent of each other) → Polish.
- US2 builds on the US1 `ThemeService`. US3's routing and Docker work is independent of the theme work after the Foundational phase.
- Within each story: tests first (they must fail), then implementation.

## Parallel Examples

- Setup: T003, T004, T005, T006 and T009 touch different files.
- US1: T015, T016 and T017 together; US2: T020, T021 and T022 together; US3: T029 and T030 together.

## Implementation Strategy

- **MVP**: Phases 1–3 (OS-matched theme on a demo view).
- Then US2 (control and persistence), US4 (consistency and contrast gates) and US3 (routing and container), with the quality gates green after each phase.
