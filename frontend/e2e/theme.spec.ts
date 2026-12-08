import { expect, test } from '@playwright/test';
import { STORAGE_KEY, presetPreference, shownTheme, stubSignedIn } from './helpers';

test.beforeEach(async ({ page }) => {
  await stubSignedIn(page);
});

test.describe('US1: comfortable theme out of the box', { tag: '@cross-browser' }, () => {
  test('REQ-FE-001: dark OS -> dark theme', async ({ page }) => {
    await page.emulateMedia({ colorScheme: 'dark' });
    await page.goto('/theme-demo');
    expect(await shownTheme(page)).toBe('dark');
  });

  test('REQ-FE-001: light OS -> light theme', async ({ page }) => {
    await page.emulateMedia({ colorScheme: 'light' });
    await page.goto('/theme-demo');
    expect(await shownTheme(page)).toBe('light');
  });

  test('REQ-FE-008: no OS preference -> light theme', async ({ page }) => {
    await page.emulateMedia({ colorScheme: 'no-preference' });
    await page.goto('/theme-demo');
    expect(await shownTheme(page)).toBe('light');
  });

  test('REQ-FE-002: follows an OS change without reload', async ({ page }) => {
    await page.emulateMedia({ colorScheme: 'light' });
    await page.goto('/theme-demo');
    await page.evaluate(() => ((window as unknown as { marker: number }).marker = 1));
    await page.emulateMedia({ colorScheme: 'dark' });
    expect(await shownTheme(page)).toBe('dark');
    expect(await page.evaluate(() => (window as unknown as { marker?: number }).marker)).toBe(1);
  });
});

test.describe('US2: choose and keep a theme', { tag: '@cross-browser' }, () => {
  test('REQ-FE-003/004/005/006: choose Light on a dark OS, keep it after reload, back to System', async ({
    page,
  }) => {
    await page.emulateMedia({ colorScheme: 'dark' });
    await page.goto('/theme-demo');
    const group = page.getByRole('radiogroup', { name: 'Colour theme' });
    await expect(group.getByRole('radio')).toHaveText([/Light/, /Dark/, /System/]);
    await expect(group.getByRole('radio', { name: 'System' })).toBeChecked();

    await page.evaluate(() => ((window as unknown as { marker: number }).marker = 1));
    await group.getByRole('radio', { name: 'Light' }).click();
    expect(await shownTheme(page)).toBe('light');
    expect(await page.evaluate(() => (window as unknown as { marker?: number }).marker)).toBe(1);
    expect(await page.evaluate((k) => localStorage.getItem(k), STORAGE_KEY)).toBe('light');

    await page.reload();
    expect(await shownTheme(page)).toBe('light');
    await expect(group.getByRole('radio', { name: 'Light' })).toBeChecked();

    await group.getByRole('radio', { name: 'System' }).click();
    expect(await shownTheme(page)).toBe('dark');
    expect(await page.evaluate((k) => localStorage.getItem(k), STORAGE_KEY)).toBe('system');
  });

  test('REQ-FE-009: saved theme is applied before first paint (no flash)', async ({ page }) => {
    await page.emulateMedia({ colorScheme: 'light' });
    await presetPreference(page, 'dark');
    // Record the <html> class at the moment <body> is created, i.e. before anything is painted.
    await page.addInitScript(() => {
      const w = window as unknown as { classAtBody?: string };
      // Init scripts run before <html> exists, so watch the whole document.
      new MutationObserver((_, obs) => {
        if (document.body) {
          w.classAtBody = document.documentElement.className;
          obs.disconnect();
        }
      }).observe(document, { childList: true, subtree: true });
    });
    await page.goto('/theme-demo');
    const classAtBody = await page.evaluate(
      () => (window as unknown as { classAtBody?: string }).classAtBody,
    );
    expect(classAtBody).toContain('theme-dark');
    expect(await shownTheme(page)).toBe('dark');
  });

  test('REQ-FE-007: invalid saved value falls back to System', async ({ page }) => {
    await page.emulateMedia({ colorScheme: 'dark' });
    await presetPreference(page, 'purple');
    await page.goto('/theme-demo');
    expect(await shownTheme(page)).toBe('dark');
    await expect(page.getByRole('radio', { name: 'System' })).toBeChecked();
  });
});
