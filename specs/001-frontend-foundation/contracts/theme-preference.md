# Contract: Theme preference (storage, DOM, service API)

This contract is shared by the pre-paint script in `index.html`, `ThemeService` and the end-to-end tests. Change all three together.

## Browser storage

| Item | Value |
|---|---|
| Storage | `window.localStorage` |
| Key | `febio.theme-preference` |
| Values | `light`, `dark`, `system` (exact lowercase strings) |
| Missing / other value / storage error | treated as `system` (REQ-FE-007) |

## DOM state on `<html>`

| Preference | Class on `<html>` | Effective CSS |
|---|---|---|
| `system` | *(neither class)* | `color-scheme: light dark` (follows OS; no OS preference → light) |
| `light` | `theme-light` | `color-scheme: light` |
| `dark` | `theme-dark` | `color-scheme: dark` |

At most one of the two classes is present at any time. The pre-paint script sets the class before first paint (REQ-FE-009). After that, `ThemeService` owns it.

## `ThemeService` public API (`frontend/src/app/core/theme/theme.service.ts`)

```ts
type ThemePreference = 'light' | 'dark' | 'system';
type ResolvedTheme = 'light' | 'dark';

@Injectable({ providedIn: 'root' })
class ThemeService {
  readonly preference: Signal<ThemePreference>;   // REQ-FE-003 (selected option)
  readonly resolvedTheme: Signal<ResolvedTheme>;  // REQ-FE-001/002/008
  setPreference(value: ThemePreference): void;    // REQ-FE-004/005
}
```

## Theme control (`<app-theme-toggle>`)

- Shows exactly three options: Light, Dark, System, with the current one marked as selected (REQ-FE-003). The control is accessible: one keyboard-operable group, `aria-label="Colour theme"`, and the selected state is exposed to assistive technology.
- Selecting an option calls `ThemeService.setPreference` (REQ-FE-004).
