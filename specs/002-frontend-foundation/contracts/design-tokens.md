# Contract: Design tokens and styling rules

Every screen and component, now and later, MUST follow this contract (REQ-FE-012, REQ-FE-013, REQ-FE-014). Stylelint enforces the colour rules.

## Where values live

| What | Only defined in | Use in components |
|---|---|---|
| Colours (both themes) | `frontend/src/styles/_theme.scss` (and the generated `_theme-colors.scss` if brand colours are added) | `var(--mat-sys-primary)`, `var(--mat-sys-on-primary)`, `var(--mat-sys-surface)`, `var(--mat-sys-on-surface)`, `var(--mat-sys-surface-container*)`, `var(--mat-sys-outline*)`, `var(--mat-sys-error)`, … |
| Type scale | `_theme.scss` (Material) | `font: var(--mat-sys-body-medium)`, `var(--mat-sys-title-large)`, … |
| Monospace (numbers, IDs, logs) | `_typography.scss` | `font-family: var(--app-font-mono)` |
| Spacing | `_tokens.scss` | `var(--app-space-1)` = 4 px … `var(--app-space-8)` = 64 px |
| Corner radius | Material | `var(--mat-sys-corner-small \| medium \| large)` |
| Layout widths, z-index | `_tokens.scss` | `var(--app-layout-max-width)`, `var(--app-z-*)` |
| Icons | Material Symbols Outlined | `<mat-icon>settings</mat-icon>` (no other icon sets, no inline SVG icons) |

## Rules

1. Use an Angular Material component when one exists, before building a custom one.
2. There are no literal colours (hex, named, `rgb()`/`hsl()`/…) outside `_theme*.scss`. Stylelint fails otherwise (REQ-FE-013).
3. Colours always come in `--mat-sys-*` pairs (`surface` + `on-surface`, …). This keeps contrast valid in both themes (REQ-FE-011).
4. Spacing uses `--app-space-*` only. There are no magic pixel margins or paddings.
5. Component-level Material customisation uses the `mat.*-overrides()` mixins inside `_theme.scss`, never `::ng-deep` or internal Material class names.
