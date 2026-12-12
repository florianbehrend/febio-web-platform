# Quickstart & Validation: Frontend Foundation & Theming

## Prerequisites

- Node 26 LTS (`frontend/.nvmrc`), npm 11
- Docker (for the container check)
- Playwright browsers, installed once: `npx playwright install chromium firefox webkit`

## Setup

```powershell
cd frontend
npm ci
```

## Validation scenarios

| # | Command / action | Expected | Covers |
|---|---|---|---|
| 1 | `npm run lint` | ESLint passes | REQ-FE-017 |
| 2 | `npm run lint:styles` | Stylelint passes. Adding `color: #fff;` to any component `.scss` makes it fail | REQ-FE-013 |
| 3 | `npm run format:check` | Prettier reports no changes | REQ-FE-017 |
| 4 | `npm run typecheck` | No TypeScript errors | REQ-FE-017 |
| 5 | `npm run test:ci` | All unit tests pass; coverage ≥ 70 % for lines, branches, functions and statements, otherwise the command fails | REQ-FE-001…007, REQ-FE-017 |
| 6 | `npm run e2e` | Playwright passes: OS-preference emulation, toggle and persistence, no flash, deep links, and axe colour-contrast with zero violations in light and dark | REQ-FE-001…011, SC-001…005 |
| 7 | `npm run check` | Runs 1–5 in one command (what CI will run later) | REQ-FE-017 |
| 8 | `npm start`, then open http://localhost:4200 | The demo view shows a button, form field, card, chip and the theme control in Inter with Material Symbols icons. Switching Light/Dark/System changes the whole page at once; after a reload the choice is kept | US1, US2 |
| 9 | `docker build -t febio-frontend .` then `docker run --rm -p 8080:8080 febio-frontend` | http://localhost:8080 shows the app; http://localhost:8080/does/not/exist shows the app's not-found view (HTTP 200), not an nginx 404 | REQ-FE-010, REQ-FE-016 |
| 10 | Browser devtools → Network while loading the app | No requests to fonts.googleapis.com, fonts.gstatic.com or any other third-party host | REQ-FE-015 |
| 11 | Change the primary palette in `src/styles/_theme.scss` and reload | Every primary-coloured element changes in both themes; no other file edited | SC-006 |
