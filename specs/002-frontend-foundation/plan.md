# Implementation Plan: Frontend Foundation & Theming

**Branch**: `001-frontend-foundation` | **Date**: 2026-11-27 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/002-frontend-foundation/spec.md`

## Summary

Create the Angular 22 frontend in `frontend/` with Angular Material as the single component library. One `mat.theme()` definition provides all colours for light and dark. Themes are switched through the CSS `color-scheme` property, so the System preference follows the OS natively. A small signal-based `ThemeService` and a pre-paint script handle the Light/Dark/System choice, its persistence and flash-free loading. Shared SCSS tokens cover spacing and layout, and fonts and icons are self-hosted. Lint, Stylelint (no literal colours), Prettier, type checks, Vitest with a 70 % coverage gate and Playwright + axe end-to-end tests enforce the spec. The app ships as a Docker image (nginx with SPA fallback). Details: [research.md](research.md).

**Change from the pre-spec idea**: PrimeNG was replaced by Angular Material because PrimeNG is no longer open source (research R2, [ADR 0001](../../docs/adr/0001-frontend-angular-material.md)).

## Technical Context

**Language/Version**: TypeScript (strict, Angular 22 default), SCSS; Node 26 LTS

**Primary Dependencies**: `@angular/*` 22.3, `@angular/material` + `@angular/cdk` 22.3, `@fontsource-variable/inter`, `@fontsource/jetbrains-mono`, `material-symbols`

**Dev Dependencies**: `angular-eslint`, `eslint-config-prettier`, `prettier`, `stylelint` + `stylelint-config-standard-scss`, `vitest` + `@vitest/coverage-v8` (via the Angular unit-test builder), `@playwright/test`, `@axe-core/playwright`

**Storage**: browser `localStorage` (theme preference only)

**Testing**: Vitest (unit/component, jsdom, 70 % thresholds); Playwright + axe (e2e, contrast, deep links)

**Target Platform**: current desktop browsers (latest two versions of Chrome, Edge, Firefox, Safari); served from an nginx container

**Project Type**: web application, frontend only for now (`frontend/`; a backend will follow in `backend/`)

**Performance Goals**: theme switch < 200 ms (SC-002); no theme flash on load (REQ-FE-009)

**Constraints**: only OSS licences that allow commercial use; no third-party CDN requests; WCAG 2.1 AA contrast; no literal colours outside the theme

**Scale/Scope**: foundation only: one temporary demo view, a not-found view, the theme control and the theme infrastructure

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design.*

| Principle / rule | Status | Notes |
|---|---|---|
| I. Spec-anchored: spec first, EARS, REQ-IDs | ✅ | Spec approved by the user 2026-11-27; REQ-FE-001…018; tests and commits reference the REQ-IDs |
| II. Test-first, ≥70 % coverage | ✅ | Tests are written before implementation per user story (tasks phase); the Vitest threshold is enforced by `npm run test:ci` |
| II. Reference cases for simulation | n/a | No simulation feature |
| III. Human approval of spec and plan | ✅ | Spec approved; **this plan awaits approval** |
| III. Independent reviewer agent on the PR | ⏳ | Applies at PR time: Claude Code Review (`.github/workflows/claude-code-review.yml`) plus Copilot review (`.github/copilot-instructions.md`), both on `main` since 2026-11-27. The PR must come from a branch in this repository, not a fork |
| IV. Controlled AI in product | n/a | No AI feature |
| V. Modular, API-first | ✅ | Frontend is separate in `frontend/`; there is no backend coupling yet; a future API client will come from OpenAPI |
| TS frontend; Docker | ✅ | TypeScript; multi-stage Dockerfile |
| OSS licences allowing commercial use | ✅ | All MIT / Apache-2.0 / OFL-1.1; MPL-2.0 only in dev/build tools that are not shipped (axe-core, lightningcss). PrimeNG rejected for this reason |
| Frameworks documented as ADR | ✅ | [docs/adr/0001-frontend-angular-material.md](../../docs/adr/0001-frontend-angular-material.md) |
| CI green (lint, types, tests, coverage) | ✅ | [`.github/workflows/frontend-ci.yml`](../../.github/workflows/frontend-ci.yml) runs `npm run check` (incl. the 70 % coverage gate), the Playwright + axe e2e tests and the Docker build on every PR that touches `frontend/`, and on pushes to `main` (issue #5). The deviation recorded for the foundation PR is resolved; see Complexity Tracking |

**Post-design re-check**: passes. The foundation PR had one justified deviation (no CI yet), resolved by issue #5; see Complexity Tracking.

## Project Structure

### Documentation (this feature)

```text
specs/002-frontend-foundation/
├── spec.md
├── plan.md                  # this file
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── theme-preference.md  # storage key, <html> classes, ThemeService API
│   └── design-tokens.md     # styling rules every screen follows
├── checklists/requirements.md
└── tasks.md                 # /speckit-tasks output
docs/adr/0001-frontend-angular-material.md
```

### Source Code (repository root)

```text
frontend/
├── Dockerfile               # pinned node:26 Alpine build → pinned nginx-unprivileged 1.30 (REQ-FE-016)
├── nginx.conf               # SPA fallback, cache headers, asset 404s (REQ-FE-010)
├── security-headers.conf    # baseline security headers, included in each nginx location
├── .dockerignore  .nvmrc  .prettierrc  .prettierignore  .stylelintrc.json  eslint.config.js
├── angular.json             # unit-test builder; runnerConfig → vitest-base.config.mts
├── vitest-base.config.mts   # coverage thresholds 70 % (REQ-FE-017)
├── package.json             # scripts: start, build, lint, lint:styles, format, format:check, typecheck, test, test:ci, e2e, check
├── playwright.config.ts     # serves the production build; chromium
├── README.md                # how to run + styling rules (links contracts/design-tokens.md)
├── e2e/
│   ├── theme.spec.ts        # REQ-FE-001…009
│   ├── a11y-contrast.spec.ts# REQ-FE-011
│   └── routing.spec.ts      # REQ-FE-010
└── src/
    ├── index.html           # pre-paint theme script (REQ-FE-009)
    ├── main.ts
    ├── styles.scss          # imports fonts, icons, styles/*
    ├── styles/
    │   ├── _theme.scss      # mat.theme(): colours, typography, density; color-scheme switching
    │   ├── _tokens.scss     # --app-space-*, --app-layout-*, --app-z-*
    │   ├── _typography.scss # --app-font-mono, base text
    │   └── _base.scss       # body background/text from --mat-sys-*
    └── app/
        ├── app.ts / app.html / app.scss / app.config.ts / app.routes.ts
        ├── core/theme/
        │   ├── theme-preference.ts      # types, storage key, parse/resolve (pure functions)
        │   ├── theme.service.ts (+ .spec.ts)
        │   └── theme-toggle/theme-toggle.ts (+ .spec.ts)   # mat-button-toggle-group
        └── pages/
            ├── theme-demo/theme-demo.ts (+ .spec.ts)        # TEMPORARY demo view, route ''
            └── not-found/not-found.ts (+ .spec.ts)          # route '**'
```

**Structure Decision**: a web-application layout with `frontend/` at the top level (REQ-FE-018), leaving room for `backend/`. Inside, `core/` holds app-wide singletons (theme) and `pages/` holds routed views. The demo page is clearly marked temporary. A deeper feature structure is deliberately not designed yet (out of scope).

## Implementation Outline (for /speckit-tasks)

1. **Scaffold**: `npx @angular/cli@22 new frontend --style=scss --routing --ssr=false --skip-git --skip-install=false`, then `ng add @angular/material` (choosing a custom theme, which is replaced by `_theme.scss`) and `ng add angular-eslint`. Add Prettier, Stylelint, fonts, icons, `.nvmrc`, `engines`, and the npm scripts.
2. **Tests first (US1/US2)**: specs for `theme-preference.ts` (parse/resolve), `ThemeService` (default system, matchMedia change, set/persist, storage-blocked fallback, invalid value, `storage` event) and `ThemeToggle` (three options, selected state, calls the service). Then the Playwright `theme.spec.ts`. Every `describe` or test title carries its REQ-ID.
3. **Implement the theme**: `_theme.scss`, the tokens, the pre-paint script, the service and the toggle, until the tests pass.
4. **Routing and pages**: demo and not-found pages with their specs; Playwright `routing.spec.ts`.
5. **Accessibility**: Playwright `a11y-contrast.spec.ts` (axe, both themes, all routes); tune the tokens until there are zero violations.
6. **Consistency gates**: Stylelint colour rules (with a negative test: a fixture file must fail), `npm run check`.
7. **Docker**: Dockerfile, `nginx.conf`, `.dockerignore`; build and run per quickstart #9.
8. **Docs**: `frontend/README.md`; mark ADR 0001 as accepted.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| Development Workflow: no CI workflow runs the lint, type, test and coverage gates for this PR | The team decided (2026-11-30) to keep CI out of this feature and add it on a separate branch right after the merge, tracked in issue #5. Every gate already runs with `npm run check`, and the author and a reviewer ran it locally | Adding CI here would widen the feature beyond its spec, which lists CI as out of scope. Until #5 lands, reviewers run `npm run check` locally before approving frontend PRs. **Resolved** by issue #5: Frontend CI (`.github/workflows/frontend-ci.yml`) |
