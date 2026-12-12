# Tasks: Design Language

**Input**: [spec.md](spec.md), [plan.md](plan.md)

## Phase 1: Tests first

- [x] T001 [US1] [US2] [US3] Write `frontend/e2e/design-language.spec.ts` for REQ-DL-001, 003, 004,
  006, 007, 008, 011, 012, 013, 015, 017, 018; run it and see it fail.
- [x] T002 [US2] Change `scene-logic.spec.ts` so the viewer reads the selected-part and card
  tokens (REQ-DL-009); run it and see it fail.

## Phase 2: Theme tokens

- [x] T003 Palette, app tokens, grid, cube mark, typography and shape in
  `frontend/src/styles/_theme.scss` (REQ-DL-003, 013, 014, 015, 017, 018, 019, 020).
- [x] T004 Page background and base styles in `frontend/src/styles/_base.scss`.

## Phase 3: Screens

- [x] T005 [US1] Sidebar, name block and cube mark in `app.scss` (REQ-DL-001, 002, 012).
- [x] T006 [US1] Workspace cards and Back/Next bar in `setup-workspace.scss` (REQ-DL-004, 006, 007).
- [x] T007 [US2] Selected-part outline on all step SCSS files (REQ-DL-008, 010, 011).
- [x] T008 [US1] Setup list, material library and not-found on cards (REQ-DL-004, 005).
- [x] T009 [US2] 3D view tokens in `scene-logic.ts` (REQ-DL-009).

## Phase 4: Contract and clean-up

- [x] T010 Update `specs/002-frontend-foundation/contracts/design-tokens.md`.
- [x] T011 Remove the issue 53 mockup files; run `npm run check` and the e2e tests.
- [x] T013 Review of pull request 72: blue warning colour instead of orange (REQ-DL-021),
  top bar in narrow windows (REQ-DL-022), interactions step in the REQ-DL-008 test; tests in
  `design-language.spec.ts`.
- [x] T012 Human review of both themes in the pull request (SC-004): approved by the project
  owner in the review of pull request 72, 2026-12-10.
- [x] T014 Tag the design-language e2e tests `@cross-browser` (review of pull request 72).
