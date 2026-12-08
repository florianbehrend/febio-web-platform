# Implementation Plan: Design Language

**Branch**: `053-design-language` | **Date**: 2026-12-08 | **Spec**: [spec.md](spec.md)

## Summary

Give the frontend its own look (issue 53) through the theme, not through one-off styles per
screen. All colour values go into `frontend/src/styles/_theme.scss` as `light-dark()` system and
app tokens; the screens' SCSS only uses tokens. No new library.

## Technical Context

**Language/Version**: TypeScript, Angular 22.3, Angular Material 22.3 (M3), SCSS
**Primary Dependencies**: none new (Inter and Material Symbols are already self-hosted)
**Testing**: Playwright + axe (e2e, computed styles in a real browser), Vitest (unit)
**Target Platform**: desktop browsers, light and dark theme
**Constraints**: REQ-FE-011 to REQ-FE-015, design-tokens contract, ADR-0001 (stay on Material)

## Constitution Check

- Principle I (spec first): spec 007 with EARS requirements `REQ-DL-001` to `REQ-DL-020`.
  A human approves the spec and the look in the pull request (SC-004).
- Principle II (tests first): `e2e/design-language.spec.ts` and the viewer unit test are
  written before the styles and fail on `main`.
- Principle V (architecture): frontend only; no API change; no new dependency, so no ADR.

## Design

### Tokens (`_theme.scss`)

- `mat.theme` keeps building the full M3 token set (now from `mat.$cyan-palette` and
  `mat.$azure-palette`; tertiary is the blue warning colour of REQ-DL-021, never orange). `mat.theme-overrides` then sets the palette of the spec exactly, each
  value as `light-dark(light, dark)` so the existing theme switch (`color-scheme`) keeps working.
- New app colour tokens, defined only in `_theme.scss`:
  `--app-page`, `--app-card`, `--app-card-line`, `--app-card-shadow`, `--app-sidebar`,
  `--app-brand`, `--app-on-brand`, `--app-nav-current`, `--app-selected-outline`,
  `--app-selected-part`, `--app-viewer-part`.
- Images with colours inside (`--app-page-grid`, `--app-brand-mark`) cannot use `light-dark()`;
  they are set per theme with `.theme-dark` and `prefers-color-scheme` selectors.
- Typography: heading shorthands (`headline-medium`, `title-large`, `title-medium`) at
  weight 600 (REQ-DL-013).
- Shape: `corner-small` 6 px, `corner-medium` 10 px, `corner-large` 12 px; buttons 8 px via
  `mat.button-overrides`; fields via `mat.form-field-overrides`.
- The select panel's radius is hard-coded by Material (`0 0 4px 4px`, no token). It gets one
  documented exception rule in `_theme.scss`, using `--mat-sys-corner-none` (REQ-DL-015, the
  approach tested in the comment on issue 53).

### Screens

- `app.scss`: the toolbar becomes a sticky left sidebar; the name block and cube mark at its
  top; the current item gets a 3 px teal bar.
- `setup-workspace.scss`: title row and step tabs on one card; the step column on a card; the
  Back/Next bar is the sticky bottom edge of that card.
- Step SCSS: `.selected` rows and cards use `outline: 2px solid var(--app-selected-outline)`
  instead of a primary border and tinted background. Geometry's name fields lose their box.
- `setup-list.scss`, `material-library.scss`, `not-found.ts`: the page section is one card.
- 3D view: `scene-logic.ts` reads `--app-card`, `--app-selected-part` and `--app-viewer-part`.

### Contract

`specs/002-frontend-foundation/contracts/design-tokens.md` gains the app colour tokens, the
select-panel exception and the cube mark (a brand mark, not an icon).

## Verification

- `npm run check` (lint, stylelint, format, types, unit tests with coverage).
- `npx playwright test` (design-language checks and the existing axe scans, both themes).
- A human looks at the pages in both themes before merging (SC-004).
