import { expect, test } from '@playwright/test';
import { presetPreference, shownTheme, stubSignedIn, wcagViolations } from './helpers';
import { SETUP_ID, referenceCase, stubSetupApi } from './setup-api-stub';

const STEPS = ['geometry', 'materials', 'loads', 'interactions', 'mesh', 'readiness'];
const routes = [
  '/theme-demo',
  '/does/not/exist',
  // The screens of spec 003, with the O-ring reference case loaded (REQ-SI-095).
  '/setups',
  '/materials',
  ...STEPS.map((step) => `/setups/${SETUP_ID}/${step}`),
];
const themes = ['light', 'dark'] as const;

test.beforeEach(async ({ page }) => {
  await stubSignedIn(page);
});

for (const theme of themes) {
  for (const route of routes) {
    test(
      `REQ-FE-011: WCAG 2.1 AA, zero violations on ${route} in ${theme} theme`,
      { tag: '@cross-browser' },
      async ({ page }) => {
        await stubSetupApi(page, referenceCase());
        await presetPreference(page, theme);
        await page.goto(route);
        await page.waitForLoadState('networkidle');
        if (route.includes(SETUP_ID)) {
          await expect(page.locator('app-model-viewer')).toHaveAttribute('data-loaded', 'true', {
            timeout: 20_000,
          });
        }
        expect(await shownTheme(page)).toBe(theme);

        expect(await wcagViolations(page)).toEqual([]);
      },
    );
  }

  test(
    `REQ-SI-095: zero violations on a setup that is not ready, with its findings (${theme})`,
    { tag: '@cross-browser' },
    async ({ page }) => {
      // No materials, loads or contacts: the report lists blocking findings and warnings.
      await stubSetupApi(page, {
        exists: true,
        name: 'O-ring seal',
        hasGeometry: true,
        filename: 'a.step',
      });
      await presetPreference(page, theme);
      await page.goto(`/setups/${SETUP_ID}/readiness`);
      await expect(page.locator('[data-findings="blocking"] a')).toHaveCount(5);
      await expect(page.locator('[data-findings="warning"] a')).toHaveCount(4);
      expect(await wcagViolations(page)).toEqual([]);

      // A mesh size that is refused shows its reason in the error colour.
      await page.goto(`/setups/${SETUP_ID}/mesh`);
      const field = page.getByLabel('Maximum mesh size of Assembly in mm');
      await field.fill('99');
      await field.press('Enter');
      await expect(page.getByText('Enter at most 21.84 mm')).toBeVisible();
      expect(await wcagViolations(page)).toEqual([]);
    },
  );
}

test(
  'REQ-SI-095: focus order follows the workspace layout and the focus is visible',
  { tag: '@cross-browser' },
  async ({ page }) => {
    await stubSetupApi(page, {
      exists: true,
      name: 'O-ring seal',
      hasGeometry: true,
      filename: 'a.step',
    });
    await page.goto(`/setups/${SETUP_ID}/readiness`);
    await expect(page.locator('[data-findings="blocking"] a')).toHaveCount(5);

    // Tab from the actions beside the name of the setup: the chip, the six steps, the main action, then the
    // findings in order.
    await page.getByRole('button', { name: 'Rename setup' }).focus();
    await page.keyboard.press('Tab');
    await expect(page.getByRole('button', { name: 'Share setup' })).toBeFocused(); // REQ-GR-073
    const seen: string[] = [];
    for (let presses = 0; presses < 10; presses += 1) {
      await page.keyboard.press('Tab');
      const focused = await page.evaluate(() => {
        const element = document.activeElement as HTMLElement;
        const style = getComputedStyle(element);
        return {
          text: (element.textContent ?? '').replace(/\s+/g, ' ').trim(),
          // A focus ring that can be seen: an outline with a width, in keyboard mode.
          ring: element.matches(':focus-visible') && parseFloat(style.outlineWidth) > 0,
          style: style.outlineStyle,
        };
      });
      expect(focused.ring, `focus ring on "${focused.text}"`).toBe(true);
      expect(focused.style).not.toBe('none');
      seen.push(focused.text);
    }
    expect(seen.slice(0, 7)).toEqual([
      expect.stringContaining('5 to fix'),
      'Geometry',
      'Materials',
      'Loads',
      'Interactions',
      'Mesh',
      'Readiness',
    ]);
    expect(seen[7]).toBe('Fix: Materials'); // REQ-SI-102
    expect(seen[8]).toContain('Assembly has no material.');
    expect(seen[9]).toContain('Assembly.2 has no material.');
  },
);
