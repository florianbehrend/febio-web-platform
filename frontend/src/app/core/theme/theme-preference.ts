// Theme preference model. Contract: specs/002-frontend-foundation/contracts/theme-preference.md

export type ThemePreference = 'light' | 'dark' | 'system';
export type ResolvedTheme = 'light' | 'dark';

export const THEME_PREFERENCES: readonly ThemePreference[] = ['light', 'dark', 'system'];

/** localStorage key shared with the pre-paint script in index.html. */
export const THEME_STORAGE_KEY = 'febio.theme-preference';

/** `<html>` classes for an explicit preference; `system` uses neither. */
export const THEME_CLASS: Readonly<Record<ResolvedTheme, string>> = {
  light: 'theme-light',
  dark: 'theme-dark',
};

/** REQ-FE-007: any missing, unreadable or unknown value is treated as `system`. */
export function parsePreference(raw: unknown): ThemePreference {
  return typeof raw === 'string' && (THEME_PREFERENCES as readonly string[]).includes(raw)
    ? (raw as ThemePreference)
    : 'system';
}

/** REQ-FE-001/008: `system` resolves to dark only when the OS asks for dark. */
export function resolveTheme(preference: ThemePreference, osPrefersDark: boolean): ResolvedTheme {
  if (preference === 'system') {
    return osPrefersDark ? 'dark' : 'light';
  }
  return preference;
}
