import { Page } from '@playwright/test';

export const STORAGE_KEY = 'febio.theme-preference';

/** Saves a theme preference before any page script runs. */
export async function presetPreference(page: Page, value: string): Promise<void> {
  await page.addInitScript(
    ([key, v]) => {
      // Only on the first load, so reload tests see what the app saved.
      if (!sessionStorage.getItem('__preset')) {
        localStorage.setItem(key, v);
        sessionStorage.setItem('__preset', '1');
      }
    },
    [STORAGE_KEY, value],
  );
}

/** Which theme is actually painted: judged by the page background luminance. */
export async function shownTheme(page: Page): Promise<'light' | 'dark'> {
  return page.evaluate(() => {
    const bg = getComputedStyle(document.body).backgroundColor;
    const probe = document.createElement('canvas').getContext('2d')!;
    probe.fillStyle = bg;
    probe.fillRect(0, 0, 1, 1);
    const [r, g, b] = probe.getImageData(0, 0, 1, 1).data;
    const luminance = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255;
    return luminance < 0.5 ? 'dark' : 'light';
  });
}
