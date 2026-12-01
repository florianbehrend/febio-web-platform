# Data Model: Frontend Foundation & Theming

All data is client-side. There is no backend data in this feature.

## ThemePreference

The user's choice in the theme control.

| Field | Type | Rules |
|---|---|---|
| value | `'light' \| 'dark' \| 'system'` | Default `'system'` (REQ-FE-001). Any other or unreadable stored value → `'system'` (REQ-FE-007). |

- **Persistence**: browser `localStorage`, key `febio.theme-preference`, raw string value ([contract](contracts/theme-preference.md)). If storage is unavailable, the preference lives in memory for the current visit only.
- **Written when**: the user selects an option (REQ-FE-005).
- **Read when**: before first paint (pre-paint script) and at app start (`ThemeService`) (REQ-FE-006, REQ-FE-009); also on `storage` events from other tabs.

## ResolvedTheme

The theme actually shown. It is derived and never stored.

| Field | Type | Rules |
|---|---|---|
| value | `'light' \| 'dark'` | `light`/`dark` preference → same value. `system` → `dark` if the OS reports `prefers-color-scheme: dark`, otherwise `light` (covers "no preference", REQ-FE-008). |

### State transitions

```text
            select Light            select Dark
 [system] ───────────────▶ [light] ─────────────▶ [dark]
    ▲  ▲                      │                     │
    │  └──── select System ───┘                     │
    └────────────────────── select System ──────────┘
 (any state can go to any other state; System re-evaluates the OS preference live, REQ-FE-002)
```

## DesignDefinitions (design-time, not runtime data)

The single source for the look (REQ-FE-012). The full contract is in [contracts/design-tokens.md](contracts/design-tokens.md).

| Group | Source | Consumed as |
|---|---|---|
| Colours (light + dark) | `src/styles/_theme.scss` → `mat.theme()` | `--mat-sys-*` CSS variables |
| Typography | `_theme.scss` (Material type scale) + `_typography.scss` | `--mat-sys-{display,headline,title,body,label}-*`, `--app-font-mono` |
| Corner radii | Material | `--mat-sys-corner-*` |
| Spacing, layout, z-index | `src/styles/_tokens.scss` | `--app-space-*`, `--app-layout-*`, `--app-z-*` |
| Icons | Material Symbols Outlined | `<mat-icon>name</mat-icon>` |
