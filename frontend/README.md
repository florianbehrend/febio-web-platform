# FEBio Web Platform: Frontend

Angular 22 + Angular Material single-page app. Spec: [`specs/002-frontend-foundation`](../specs/002-frontend-foundation/spec.md). Decision record: [ADR 0001](../docs/adr/0001-frontend-angular-material.md).

## Prerequisites

- Node 26 LTS (see `.nvmrc`), npm 11. Angular CLI 22 requires Node `^22.22.3`, `^24.15.0` or `>=26`; older patch releases such as 22.21 fail.
- Docker (for the container image)
- For the e2e tests, once: `npx playwright install chromium firefox webkit`

## Commands

| Command                           | What it does                                                                                                                                                       |
| --------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `npm ci`                          | Install dependencies                                                                                                                                               |
| `npm start`                       | Dev server on http://localhost:4200                                                                                                                                |
| `npm run build`                   | Production build to `dist/frontend/browser`                                                                                                                        |
| `npm run lint`                    | ESLint (TypeScript + templates, incl. accessibility rules), plus a self-test of our own rules                                                                      |
| `npm run lint:styles`             | Stylelint, plus a self-test proving literal colours are rejected                                                                                                   |
| `npm run format` / `format:check` | Prettier                                                                                                                                                           |
| `npm run typecheck`               | TypeScript, app + specs                                                                                                                                            |
| `npm test`                        | Unit tests (Vitest), watch mode                                                                                                                                    |
| `npm run test:ci`                 | Unit tests once with coverage; **fails below 70 %**                                                                                                                |
| `npm run e2e`                     | Playwright against the production build, API answered in the tests: theme, deep links, sign-in, setup screens with the 3D preview, axe WCAG 2.1 AA in light + dark |
| `npm run api:generate`            | Write `src/app/core/api/schema.d.ts` from `../backend/openapi.json`; `api:check` fails when the committed file differs                                             |
| `npm run check`                   | lint + lint:styles + format:check + typecheck + api:check + test:ci (the CI gate)                                                                                  |

`npm run e2e` runs every test in Chromium, Firefox and WebKit. For one browser: `npx playwright test --project=chromium`.
Headless Firefox has no WebGL, so the tests with the 3D preview fail there; on Linux without a
display run `PLAYWRIGHT_FIREFOX_HEADED=1 xvfb-run --auto-servernum npm run e2e -- --project=firefox`, as CI
does.

The supported browsers are the latest two versions of Chrome, Edge, Firefox and Safari (REQ-FE-019).
Tests whose result can depend on the browser (axe scans, keyboard and focus, theme, the 3D
preview, dropdown overlays, sticky footer) carry the tag `@cross-browser`. CI runs them in
Firefox and WebKit on every push to `main`; pull requests run Chromium only, to save Actions
minutes; the weekly run (Mondays) and "Run workflow" on any branch run every test in all three
browsers. Before merging a change that may behave differently per browser, start "Frontend CI"
with "Run workflow" on its branch. A new test that checks such behaviour gets the tag:
`test('REQ-…: …', { tag: '@cross-browser' }, async ({ page }) => …)`.

### Docker

```powershell
docker build -t febio-frontend .
docker run --rm -p 8080:8080 febio-frontend
```

The app is served by unprivileged nginx on port 8080. Every app URL falls back to `index.html`.

## Continuous integration

[`.github/workflows/frontend-ci.yml`](../.github/workflows/frontend-ci.yml) runs on every pull request and on pushes to `main`. Its jobs run only when `frontend/**` or the workflow itself changed; otherwise they are skipped, which counts as passed. Every Monday at 06:00 UTC it also runs the `audit` job alone, so new advisories show up without a code change.

| Job      | What it runs                                                                                                                                                                                                                                          |
| -------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `check`  | `npm ci` + `npm run check` on the Node version from `.nvmrc`; uploads `coverage/`                                                                                                                                                                     |
| `audit`  | `npm audit --audit-level=high` (fails on high or critical advisories, dev dependencies included) and `npm audit signatures`                                                                                                                           |
| `e2e`    | one job per browser, in parallel: Chromium on pull requests; Chromium plus Firefox and WebKit (`@cross-browser` tests) on `main`; all tests in all three weekly and on "Run workflow". Firefox under `xvfb-run`; uploads report and traces on failure |
| `docker` | `docker build`, then a smoke test that `/` and a deep link return the app                                                                                                                                                                             |

Run `npm run check` and `npm run e2e` locally before pushing to catch the same failures.

### Bundle budget

The production build warns when the initial bundle (everything loaded before the first page) exceeds 650 kB and fails above 1 MB (`budgets` in `angular.json`). Most of the initial bundle is Angular, Angular Material and the CDK, which the app shell needs; it was about 580 kB raw (135 kB transferred) in spec 003. Large libraries such as three.js belong in a lazy route, not in the initial bundle. If the warning appears, first check whether such a library was pulled into the initial bundle (`ng build --stats-json`) before raising the budget.

## Styling rules (keep the look unified)

The full contract is [`contracts/design-tokens.md`](../specs/002-frontend-foundation/contracts/design-tokens.md). In short:

1. **Use an Angular Material component first.** Build a custom one only when Material has none. ESLint rejects native controls that the browser draws outside the theme, such as `<select>` (REQ-FE-020).
2. **Colours only from `--mat-sys-*` tokens**, always in pairs (`surface` / `on-surface`, `primary` / `on-primary`, …). Literal colours (hex, named, `rgb()`, …) are allowed only in `src/styles/_theme*.scss`; Stylelint fails anywhere else.
3. **Spacing** only from `--app-space-1` (4 px) … `--app-space-8` (64 px); layout and z-index from `--app-layout-*` / `--app-z-*` (`src/styles/_tokens.scss`).
4. **Type** from Material's scale (`font: var(--mat-sys-body-medium)`, `--mat-sys-title-large`, …). Use `var(--app-font-mono)` or `<code>` for numbers, IDs and logs.
5. **Icons** only from Material Symbols Outlined: `<mat-icon>settings</mat-icon>`.
6. **Customise Material** via `mat.*-overrides()` in `_theme.scss`, never with `::ng-deep` or Material's internal classes.
7. **Brand colours**: change the palettes in `src/styles/_theme.scss` (or generate them with `ng generate @angular/material:theme-color`). Nothing else needs to change.

## Theme (light / dark / system)

- `src/app/core/theme/`: `ThemeService` (signals) and `<app-theme-toggle>`.
- The pre-paint script in `src/index.html` prevents a flash of the wrong theme.
- The storage key, `<html>` classes and service API are in [`contracts/theme-preference.md`](../specs/002-frontend-foundation/contracts/theme-preference.md).

## Layout

```text
src/
├── styles/            # _theme (colours, type), _tokens (spacing, layout), _typography, _base
├── app/core/theme/    # theme service + toggle
├── app/core/api/      # ApiClient (the only place with API paths), schema.d.ts (generated), problem.ts
├── app/pages/         # routed views (sign-in, change-password, not-found; theme-demo is TEMPORARY at /theme-demo)
└── app/features/
    ├── setups/        # setup list, workspace, SetupStore, 3D preview (model-viewer), dialogs
    │   └── steps/     # one component per step: geometry, materials, loads, interactions, mesh, readiness
    └── materials/     # material library and its dialog
e2e/                   # Playwright + axe tests; setup-api-stub.ts answers the API in the tests
```

## API access

- Components call the backend only through `ApiClient` (`src/app/core/api/api-client.ts`).
  An ESLint rule rejects `HttpClient` and API paths anywhere else (REQ-SI-091, ADR-009).
- The types come from the backend's description: `npm run api:generate` writes
  `schema.d.ts` from `../backend/openapi.json`. `npm run api:check` (part of
  `npm run check`) fails when the committed file differs, so regenerate it after every API
  change.
- Requests go to the same origin, `/api/v1/…`. In Docker, nginx passes them to the API
  (`nginx.conf`, upload limit `NGINX_MAX_BODY_SIZE`); with `npm start`,
  `proxy.conf.json` does the same.
- A 422 answer is turned into messages per form field by `toFormErrors` (`problem.ts`).

## Setup workspace

- One `SetupStore` per open setup holds the setup, the selected part and the save state.
  Every change is sent at once and ends with a read of the setup, so the readiness chip and
  the Readiness step always show the stored state (REQ-SI-086, REQ-SI-094).
- The 3D preview (`model-viewer`, three.js, ADR-008) loads the display file through
  `ApiClient.getGeometryPreview`. The part list beside it is the keyboard alternative to
  picking a part in the preview.
