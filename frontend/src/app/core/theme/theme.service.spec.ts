import { TestBed } from '@angular/core/testing';
import { ThemeService } from './theme.service';
import { THEME_STORAGE_KEY } from './theme-preference';

type Listener = (e: { matches: boolean }) => void;

/** Controllable stand-in for window.matchMedia('(prefers-color-scheme: dark)'). */
class FakeMediaQueryList {
  private listeners: Listener[] = [];
  constructor(public matches: boolean) {}
  addEventListener(_type: string, l: Listener) {
    this.listeners.push(l);
  }
  removeEventListener(_type: string, l: Listener) {
    this.listeners = this.listeners.filter((x) => x !== l);
  }
  setOsDark(matches: boolean) {
    this.matches = matches;
    this.listeners.forEach((l) => l({ matches }));
  }
}

describe('ThemeService', () => {
  let mql: FakeMediaQueryList;
  const html = document.documentElement;

  function createService(osDark = false): ThemeService {
    mql = new FakeMediaQueryList(osDark);
    vi.stubGlobal(
      'matchMedia',
      vi.fn(() => mql),
    );
    TestBed.configureTestingModule({});
    return TestBed.inject(ThemeService);
  }

  beforeEach(() => {
    localStorage.clear();
    html.classList.remove('theme-light', 'theme-dark');
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    TestBed.resetTestingModule();
  });

  describe('US1: OS theme by default', () => {
    it('REQ-FE-001: defaults to "system" and resolves to the OS theme (dark)', () => {
      const s = createService(true);
      expect(s.preference()).toBe('system');
      expect(s.resolvedTheme()).toBe('dark');
    });

    it('REQ-FE-001/REQ-FE-008: resolves to light when the OS is light or has no preference', () => {
      expect(createService(false).resolvedTheme()).toBe('light');
    });

    it('REQ-FE-002: follows OS changes live while on "system"', () => {
      const s = createService(false);
      mql.setOsDark(true);
      expect(s.resolvedTheme()).toBe('dark');
      mql.setOsDark(false);
      expect(s.resolvedTheme()).toBe('light');
    });

    it('REQ-FE-001: sets no theme class on <html> for "system" (CSS follows the OS)', () => {
      createService(true);
      expect(html.classList.contains('theme-light')).toBe(false);
      expect(html.classList.contains('theme-dark')).toBe(false);
    });
  });

  describe('US2: choose and keep a theme', () => {
    it('REQ-FE-004: applies an explicit choice immediately via exactly one <html> class', () => {
      const s = createService(true);
      s.setPreference('light');
      expect(s.resolvedTheme()).toBe('light');
      expect(html.classList.contains('theme-light')).toBe(true);
      expect(html.classList.contains('theme-dark')).toBe(false);

      s.setPreference('dark');
      expect(html.classList.contains('theme-dark')).toBe(true);
      expect(html.classList.contains('theme-light')).toBe(false);

      s.setPreference('system');
      expect(html.classList.contains('theme-dark')).toBe(false);
      expect(html.classList.contains('theme-light')).toBe(false);
    });

    it('REQ-FE-002: an explicit choice ignores OS changes', () => {
      const s = createService(false);
      s.setPreference('light');
      mql.setOsDark(true);
      expect(s.resolvedTheme()).toBe('light');
    });

    it('REQ-FE-005: saves the choice in localStorage', () => {
      const s = createService();
      s.setPreference('dark');
      expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe('dark');
      s.setPreference('system');
      expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe('system');
    });

    it('REQ-FE-006: restores a saved preference on start', () => {
      localStorage.setItem(THEME_STORAGE_KEY, 'light');
      const s = createService(true);
      expect(s.preference()).toBe('light');
      expect(s.resolvedTheme()).toBe('light');
      expect(html.classList.contains('theme-light')).toBe(true);
    });

    it('REQ-FE-007: an invalid saved value is treated as "system"', () => {
      localStorage.setItem(THEME_STORAGE_KEY, 'purple');
      expect(createService(true).preference()).toBe('system');
    });

    it('REQ-FE-007: works in memory when storage is blocked', () => {
      vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
        throw new Error('SecurityError');
      });
      vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
        throw new Error('SecurityError');
      });
      const s = createService(false);
      expect(s.preference()).toBe('system');
      expect(() => s.setPreference('dark')).not.toThrow();
      expect(s.resolvedTheme()).toBe('dark');
    });

    it('picks up a change made in another tab (storage event)', () => {
      const s = createService(false);
      window.dispatchEvent(
        new StorageEvent('storage', { key: THEME_STORAGE_KEY, newValue: 'dark' }),
      );
      expect(s.preference()).toBe('dark');
      expect(html.classList.contains('theme-dark')).toBe(true);
      window.dispatchEvent(new StorageEvent('storage', { key: 'other', newValue: 'light' }));
      expect(s.preference()).toBe('dark');
    });

    it('REQ-FE-007: falls back to "system" when another tab clears all storage (key null)', () => {
      const s = createService(false);
      s.setPreference('dark');
      window.dispatchEvent(new StorageEvent('storage', { key: null, newValue: null }));
      expect(s.preference()).toBe('system');
      expect(html.classList.contains('theme-dark')).toBe(false);
    });
  });
});
