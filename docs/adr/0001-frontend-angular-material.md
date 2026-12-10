# ADR 0001: Frontend framework and UI component library

- **Status**: Accepted (plan approved 2026-11-27)
- **Date**: 2026-11-27
- **Feature**: [specs/002-frontend-foundation](../../specs/002-frontend-foundation/spec.md)

## Context

The FEBio web platform needs a TypeScript frontend (constitution: Technical Constraints) with a unified look that five students and several AI agents can extend consistently. The spec requires light and dark themes, WCAG 2.1 AA contrast, one source of truth for design values, self-hosted fonts and icons, and delivery as a Docker container. The constitution only allows open-source dependencies whose licences permit commercial use, because the product is built for the project partner.

## Decision

1. **Angular 22** (MIT), standalone components, zoneless, signals, SCSS, no SSR, in the top-level `frontend/` folder.
2. **Angular Material + CDK 22** (MIT) as the only UI component library, using Material 3 design tokens.
3. **Theming**: a single `mat.theme()` definition with `theme-type: color-scheme`. Switching between light and dark is done only through the CSS `color-scheme` property on `<html>`. The user's Light/Dark/System preference is stored in `localStorage`.
4. **Fonts and icons**, self-hosted: Inter (OFL-1.1), JetBrains Mono (OFL-1.1) and Material Symbols Outlined (Apache-2.0).
5. **Quality tooling**: angular-eslint, Prettier, Stylelint (literal colours forbidden outside the theme files), Vitest with a 70 % coverage threshold, and Playwright + axe-core (dev-only) for end-to-end and contrast checks.
6. **Delivery**: a multi-stage Docker build (Node 26 → unprivileged nginx) with an SPA fallback.

## Alternatives considered

- **PrimeNG**: initially preferred for its rich data tables. It was rejected because since 2026 `primeng`, `@primeuix/themes` and `primeicons` are distributed under the proprietary *PrimeUI License*: a licence key is required, and the free tier is limited to organisations with fewer than 5 developers and less than USD 1M revenue. This conflicts with the constitution's open-source licence rule.
- **Tailwind CSS + Spartan/ng** (MIT): maximum visual freedom, but every component must be styled and maintained in-repo. That is more work and more drift risk for a small team.
- **React / Vue**: not chosen by the team.

## Consequences

- Positive: no licence risk; the library is released in lock-step with Angular; dark mode and contrast-safe colour pairs come built in; brand colours can be changed in one file.
- Negative: Material's look is recognisable and needs deliberate token tuning to feel like a product of its own. Advanced data grids (tree tables, pivoting) are not included. If they are needed later, they are built on the CDK table or chosen under a separate ADR.
- Licence hygiene: every runtime dependency is MIT, Apache-2.0 or OFL-1.1. MPL-2.0 (weak, file-level copyleft) appears only in dev/build tools that are not shipped in the bundle: `@axe-core/playwright` and `axe-core` (e2e accessibility tests) and `lightningcss` (CSS processing inside `@angular/build`). We use them unmodified, so MPL-2.0 places no obligations on our code.
