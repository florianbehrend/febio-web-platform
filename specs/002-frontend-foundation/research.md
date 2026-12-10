# Research: Frontend Foundation & Theming

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Date**: 2026-11-27

Versions and licences below were checked against the npm registry on 2026-11-27.

## R1. Frontend framework

- **Decision**: Angular 22 (`@angular/cli` / `@angular/core` 22.3.x, MIT), standalone components, zoneless change detection, signals, SCSS, no SSR.
- **Rationale**: Chosen by the team. TypeScript-first (constitution: frontend in TypeScript), strong conventions that help five people and several agents write uniform code, first-party router/forms/HTTP, CLI generators.
- **Alternatives considered**: React, Vue (not chosen by the team). SSR not needed: internal tool, no SEO.

## R2. Component library — licence check

- **Decision**: **Angular Material + CDK 22.3.x (MIT)**.
- **Rationale**: The originally preferred PrimeNG is **no longer open source**. `primeng` 22.x (and recent 20.x/21.x patch releases), `@primeuix/themes` 3.x and `primeicons` 8.x ship under the proprietary "PrimeUI License": a licence key is required, and the free Community tier only covers organisations with fewer than 5 developers and less than USD 1M revenue. That breaks the constitution's rule "only open-source dependencies whose licences allow commercial use", and the product is for the project partner. The user chose Angular Material on 2026-11-27. Angular Material is maintained by the Angular team, is released in lock-step with Angular, and provides Material 3 design tokens (`--mat-sys-*`) and light/dark support built in.
- **Alternatives considered**: PrimeNG with purchased licences (would need a constitution amendment; rejected). Pinning an old MIT PrimeNG (incompatible with Angular 22, no fixes; rejected). Tailwind + Spartan/ng (MIT, but more styling work for a consistent result; rejected for now).

## R3. Theming and light/dark switching

- **Decision**: One Sass theme file, `src/styles/_theme.scss`, calls `mat.theme()` with `theme-type: color-scheme`. Material then emits all system colours as CSS `light-dark()` values. The active theme is chosen purely through the CSS `color-scheme` property on `<html>`:
  - preference **System**: no class → `color-scheme: light dark`, so the browser follows the OS natively, including live changes (REQ-FE-001, REQ-FE-002, REQ-FE-008: browsers without a preference resolve to light);
  - preference **Light** / **Dark**: class `theme-light` / `theme-dark` on `<html>` → `color-scheme: light` / `dark` (REQ-FE-004).
- **Rationale**: Switching themes needs no JavaScript re-render and no second stylesheet, so it is instant (SC-002) and impossible to apply only partially. Every Material component and every app style that uses `--mat-sys-*` variables follows automatically.
- **Brand colours**: Start with the built-in `mat.$azure-palette` (primary) and `mat.$blue-palette` (tertiary): a neutral, professional blue. To adopt brand colours later, run `ng generate @angular/material:theme-color` with the brand hex values; it generates `_theme-colors.scss`, which `_theme.scss` imports. That is still one place to edit (REQ-FE-012, SC-006).
- **Alternatives considered**: A class-based dark theme with two full `mat.theme()` outputs (more CSS, needs JS for System mode). Rejected.

## R4. Persisting the preference and avoiding a theme flash

- **Decision**:
  - `ThemeService` (signals) owns `preference: 'light' | 'dark' | 'system'` and a computed `resolvedTheme: 'light' | 'dark'` (via `matchMedia('(prefers-color-scheme: dark)')` with a change listener). It writes the preference to `localStorage` key `febio.theme-preference` and toggles the `<html>` classes.
  - A tiny inline script in `index.html`, run before the first paint, reads the same key and sets the class. Because System needs no class at all, the only possible flash (stored Light/Dark differing from the OS) is prevented (REQ-FE-009).
  - Invalid or unreadable values, and `localStorage` exceptions (privacy mode), fall back to `system` (REQ-FE-007). Setting the theme still works in memory when storage is blocked.
  - A `storage` event listener updates other open tabs (edge case in the spec).
- **Rationale**: Standard approach, no dependency. The storage key and its values are documented as a contract ([contracts/theme-preference.md](contracts/theme-preference.md)).
- **Alternatives considered**: Cookies (unnecessary to send to a server). `APP_INITIALIZER` only (runs after the bundle loads, so the page could flash first).

## R5. Typography and icons (self-hosted)

- **Decision**:
  - Fonts: `@fontsource-variable/inter` for the UI and `@fontsource/jetbrains-mono` for numbers, IDs and logs. Both OFL-1.1, imported in `styles.scss`, and bundled by the Angular build.
  - Icons: `material-symbols` (Apache-2.0), outlined style only, self-hosted. Used through `<mat-icon>` with the font set `material-symbols-outlined`, registered once via `MatIconRegistry.setDefaultFontSetClass`.
  - Plugged into Material via `typography: (plain-family: …, brand-family: …)` in `mat.theme()`.
- **Rationale**: REQ-FE-014 (one icon set, one UI typeface plus one monospace face), REQ-FE-015 (no third-party CDN; also GDPR-friendly for a German company). Material Symbols is the set Material components are designed around.
- **Alternatives considered**: Google Fonts CDN (violates REQ-FE-015). Roboto (fine, but Inter reads better for dense engineering UIs). Lucide icons (would mix two styles with Material components).

## R6. Shared design tokens beyond Material

- **Decision**: `src/styles/_tokens.scss` defines app-level CSS custom properties that Material does not cover: spacing scale `--app-space-0…8` (4 px base), layout widths, z-index layers, and the monospace family. Colours are **never** defined here as literals; app styles use `--mat-sys-*` (for example `--mat-sys-surface`, `--mat-sys-primary`, `--mat-sys-on-surface`). Corner radii use Material's `--mat-sys-corner-*`.
- **Rationale**: REQ-FE-012: one source for colours (the theme) and for spacing and layout (the tokens).

## R7. Enforcing consistency (lint, format, styles)

- **Decision**:
  - ESLint via `ng add angular-eslint` (22.x, MIT) plus `eslint-config-prettier`.
  - Prettier 3.x (MIT).
  - Stylelint 18 with `stylelint-config-standard-scss` (MIT). Rules `color-no-hex: true`, `color-named: never` and `function-disallowed-list: [rgb, rgba, hsl, hsla, hwb, lab, lch, oklab, oklch]` apply to all SCSS, with an `overrides` entry that turns them off only for `src/styles/_theme*.scss` (REQ-FE-013).
  - Type checking: `tsc --noEmit -p tsconfig.app.json` and `tsconfig.spec.json` with `strict` (the CLI default).
- **Rationale**: Hard-coded colours are the most common source of visual drift and of broken dark mode, so the linter blocks them.

## R8. Testing and coverage

- **Decision**:
  - Unit and component tests: the Angular CLI default runner (`@angular/build:unit-test` with Vitest 5, jsdom), with `@vitest/coverage-v8`. A 70 % threshold for lines, branches, functions and statements is configured in `frontend/vitest-base.config.mts` (`coverage.thresholds`), which `angular.json` passes to the builder as `runnerConfig` (REQ-FE-017).
  - End-to-end and accessibility: Playwright (`@playwright/test`, Apache-2.0) plus `@axe-core/playwright` (MPL-2.0; a dev-only test tool that is not shipped, so this is fine for commercial use). It runs against the production build served exactly like the container serves it. Each test names the REQ-IDs it covers.
    - Contrast: axe `color-contrast` rule (WCAG 2.1 AA) on every route in light and in dark (REQ-FE-011, SC-004). jsdom cannot compute real colours, so this must run in a real browser.
    - OS preference: Playwright `colorScheme: 'dark' | 'light' | 'no-preference'` emulation (REQ-FE-001, REQ-FE-002, REQ-FE-008).
    - No flash: with a stored preference, assert that the `<html>` class is present at `DOMContentLoaded` before Angular bootstraps (REQ-FE-009).
    - Deep links: open `/some/unknown/route` and reload `/`; expect the app (not-found view), not a server error (REQ-FE-010).
- **Rationale**: Constitution Principle II (test-first, 70 % coverage). Playwright gives real-browser checks for what unit tests cannot see.

## R9. Container delivery

- **Decision**: Multi-stage `frontend/Dockerfile`:
  1. `node:26-alpine`: `npm ci`, then `npm run build`.
  2. `nginxinc/nginx-unprivileged:alpine` serves `dist/frontend/browser` on port 8080.
  `nginx.conf` uses `try_files $uri $uri/ /index.html` for SPA routes (REQ-FE-010), `Cache-Control: immutable` for hashed assets, and `no-cache` for `index.html`. A `.dockerignore` excludes `node_modules`, `dist`, `.angular` and test output.
- **Rationale**: REQ-FE-016 (constitution: everything runs in Docker). The unprivileged image runs nginx without root.
- **Node version**: Angular 22 supports `^22.22.3 || ^24.15.0 || >=26`. Node 26 is the current Active LTS and matches local development. Pin it in `.nvmrc` and `engines`.

## R10. Out-of-scope follow-ups (recorded, not built)

- CI pipeline (GitHub Actions) running `npm run check` and the e2e tests.
- A root `docker-compose.yml` together with the backend.
- An API client generated from the backend's OpenAPI description.
- Brand palette from the project partner, if one is provided.
- A strict Content-Security-Policy (the inline pre-paint script will then need a hash).
