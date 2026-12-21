# Contract: Design tokens and styling rules

Every screen and component, now and later, MUST follow this contract (REQ-FE-012, REQ-FE-013, REQ-FE-014, REQ-FE-020). Stylelint enforces the colour rules, and ESLint rejects native controls that break rule 1.

## Where values live

| What | Only defined in | Use in components |
|---|---|---|
| Colours (both themes) | `frontend/src/styles/_theme.scss` (and the generated `_theme-colors.scss` if brand colours are added) | `var(--mat-sys-primary)`, `var(--mat-sys-on-primary)`, `var(--mat-sys-surface)`, `var(--mat-sys-on-surface)`, `var(--mat-sys-surface-container*)`, `var(--mat-sys-outline*)`, `var(--mat-sys-error)`, … |
| Design-language colours (spec 007) | `_theme.scss` | `var(--app-page)`, `var(--app-card)`, `var(--app-card-line)`, `var(--app-card-shadow)`, `var(--app-sidebar)`, `var(--app-brand)` + `var(--app-on-brand)`, `var(--app-nav-current)`, `var(--app-selected-outline)`, `var(--app-selected-part)`, `var(--app-viewer-part)` |
| Page grid and cube mark (spec 007) | `_theme.scss` | `var(--app-page-grid)` (body background), `var(--app-brand-mark)` (sidebar name block) |
| Type scale | `_theme.scss` (Material) | `font: var(--mat-sys-body-medium)`, `var(--mat-sys-title-large)`, … |
| Monospace (numbers, IDs, logs) | `_typography.scss` | `font-family: var(--app-font-mono)` |
| Spacing | `_tokens.scss` | `var(--app-space-1)` = 4 px … `var(--app-space-8)` = 64 px |
| Corner radius | Material | `var(--mat-sys-corner-small \| medium \| large)` |
| Layout widths, z-index | `_tokens.scss` | `var(--app-layout-max-width)`, `var(--app-layout-sidebar-width)`, `var(--app-z-*)` |
| Icons | Material Symbols Outlined | `<mat-icon>settings</mat-icon>` (no other icon sets, no inline SVG icons; the cube mark of spec 007 is a brand mark, not an icon) |

## Rules

1. Controls come from Angular Material or from our own components, so that every part of them is drawn by the page from the theme (REQ-FE-011, REQ-FE-012, REQ-FE-020):
   - Use the dedicated Angular Material component when one exists (`mat-select`, `mat-checkbox`, `mat-datepicker`, …).
   - Where none fits, build an app component from the Angular CDK and the theme tokens.
   - Use a native HTML control directly only where the browser draws nothing of it outside the theme. Text and number fields with `matInput` qualify; the browser draws the spin buttons of `<input type="number">`, so `styles/_base.scss` hides them for every number field. The option list of `<select>` and the pickers of `<input type="date">`, `"time"` or `"color"` do not, also not with `matNativeControl`: the browser draws them, and in Firefox's dark mode a native option list was near-black on black (issue #63). ESLint rejects `<select>`, `<datalist>`, `<progress>`, `<meter>` and `<input>` with a fixed `type` of `checkbox`, `radio`, `range`, `color`, `date`, `datetime-local`, `month`, `time` or `week`; a type bound with `[type]`, and whether an `<input type="file">` is visually hidden, are left to the review.
   - Dialogs of the operating system, such as the file chooser, are exempt when the control on the page is our own (for example a visually hidden `<input type="file">` behind a drop zone).
2. There are no literal colours (hex, named, `rgb()`/`hsl()`/…) outside `_theme*.scss`. Stylelint fails otherwise (REQ-FE-013).
3. Colours always come in `--mat-sys-*` pairs (`surface` + `on-surface`, …). This keeps contrast valid in both themes (REQ-FE-011).
4. Spacing uses `--app-space-*` only. There are no magic pixel margins or paddings.
5. Component-level Material customisation uses the `mat.*-overrides()` mixins inside `_theme.scss`, never `::ng-deep` or internal Material class names. The one exception is the option list of `mat-select`: Material 22.3 hard-codes its corner radius and has no token for it, so `_theme.scss` sets it with a documented rule (REQ-DL-015).
6. Text never sits directly on the page background: screens put their content on a surface (`--app-card` with `--app-card-line` and `--app-card-shadow`, a dialog, a menu or the sidebar) (REQ-DL-004).
7. The honey colours (`--app-selected-outline`, `--app-selected-part`) mark only the selected part: an outline on its card or row, and its colour in the 3D view (REQ-DL-008 to REQ-DL-010). Warnings use `--mat-sys-tertiary`, a blue that is never close to honey (REQ-DL-021).
