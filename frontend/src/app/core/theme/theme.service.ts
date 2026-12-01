import { DOCUMENT, DestroyRef, Injectable, computed, inject, signal } from '@angular/core';
import {
  ResolvedTheme,
  THEME_CLASS,
  THEME_STORAGE_KEY,
  ThemePreference,
  parsePreference,
  resolveTheme,
} from './theme-preference';

/**
 * Owns the Light/Dark/System preference (REQ-FE-001…007).
 * Contract: specs/002-frontend-foundation/contracts/theme-preference.md
 *
 * The visual switch itself is pure CSS (`color-scheme` on <html>, see styles/_theme.scss).
 * This service only sets the class for explicit choices, persists the choice and
 * exposes the resolved theme for components that need to know it.
 */
@Injectable({ providedIn: 'root' })
export class ThemeService {
  private readonly document = inject(DOCUMENT);
  private readonly window = this.document.defaultView;

  private readonly osPrefersDark = signal(false);
  private readonly preferenceState = signal<ThemePreference>('system');

  /** The option selected in the theme control (REQ-FE-003). */
  readonly preference = this.preferenceState.asReadonly();

  /** The theme actually shown (REQ-FE-001, REQ-FE-002, REQ-FE-008). */
  readonly resolvedTheme = computed<ResolvedTheme>(() =>
    resolveTheme(this.preferenceState(), this.osPrefersDark()),
  );

  constructor() {
    const destroyRef = inject(DestroyRef);

    const mql = this.window?.matchMedia?.('(prefers-color-scheme: dark)');
    if (mql) {
      this.osPrefersDark.set(mql.matches);
      const onOsChange = (e: { matches: boolean }) => this.osPrefersDark.set(e.matches);
      mql.addEventListener('change', onOsChange);
      destroyRef.onDestroy(() => mql.removeEventListener('change', onOsChange));
    }

    // Other tabs changed the preference. `key === null` means another tab called
    // localStorage.clear(); newValue is then null, which parses to System (REQ-FE-007).
    const onStorage = (e: StorageEvent) => {
      if (e.key === THEME_STORAGE_KEY || e.key === null) {
        this.apply(parsePreference(e.newValue));
      }
    };
    this.window?.addEventListener('storage', onStorage);
    destroyRef.onDestroy(() => this.window?.removeEventListener('storage', onStorage));

    this.apply(parsePreference(this.readStored())); // REQ-FE-006, REQ-FE-007
  }

  /** REQ-FE-004 (apply immediately) and REQ-FE-005 (persist). */
  setPreference(preference: ThemePreference): void {
    this.apply(preference);
    try {
      this.window?.localStorage.setItem(THEME_STORAGE_KEY, preference);
    } catch {
      // Storage blocked (privacy mode): keep the choice in memory for this visit (REQ-FE-007).
    }
  }

  private apply(preference: ThemePreference): void {
    this.preferenceState.set(preference);
    const classList = this.document.documentElement.classList;
    classList.toggle(THEME_CLASS.light, preference === 'light');
    classList.toggle(THEME_CLASS.dark, preference === 'dark');
  }

  private readStored(): string | null {
    try {
      return this.window?.localStorage.getItem(THEME_STORAGE_KEY) ?? null;
    } catch {
      return null;
    }
  }
}
