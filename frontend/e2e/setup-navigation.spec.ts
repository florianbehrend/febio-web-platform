import { Page, expect, test } from '@playwright/test';
import { stubSignedIn } from './helpers';
import { SETUP_ID, referenceCase, stubSetupApi } from './setup-api-stub';

/**
 * Moving through a setup (issue #54; REQ-SI-097 to REQ-SI-103): from the first step to the
 * last and back to the list of setups, without the step bar and without the app header.
 */
const STEPS = ['Geometry', 'Materials', 'Loads', 'Interactions', 'Mesh', 'Readiness'];

function footer(page: Page) {
  return page.getByRole('navigation', { name: 'Previous and next step' });
}

test.describe('Moving through a setup', () => {
  test.beforeEach(async ({ page }) => {
    await stubSignedIn(page);
  });

  test('REQ-SI-097, REQ-SI-101, REQ-SI-103: forward through all six steps, then back to the list', async ({
    page,
  }) => {
    await stubSetupApi(page, referenceCase());
    await page.goto(`/setups/${SETUP_ID}/geometry`);
    await expect(footer(page).getByRole('link')).toHaveAccessibleName('Next: Materials');

    for (const [index, name] of STEPS.entries()) {
      await expect(page.getByRole('heading', { level: 2, name, exact: true })).toBeVisible();
      await expect(
        page.getByRole('navigation', { name: 'Steps' }).locator('[aria-current="step"]'),
      ).toHaveText(name);
      if (index > 0) {
        // "Next" put the focus on the heading of the step it opened.
        await expect(page.getByRole('heading', { level: 2, name, exact: true })).toBeFocused();
      }
      const next = STEPS[index + 1];
      if (next) {
        await footer(page)
          .getByRole('link', { name: `Next: ${next}` })
          .click();
      }
    }
    await expect(footer(page).getByRole('link')).toHaveAccessibleName('Back: Mesh');

    await page.getByRole('link', { name: 'Back to setups' }).click();
    await expect(page).toHaveURL('/setups');
  });

  test(
    'REQ-SI-097, REQ-SI-100: back through the steps by keyboard, and to the list beside the name',
    { tag: '@cross-browser' },
    async ({ page }) => {
      await stubSetupApi(page, referenceCase());
      await page.goto(`/setups/${SETUP_ID}/readiness`);
      for (const name of [...STEPS].reverse().slice(1)) {
        const back = footer(page).getByRole('link', { name: `Back: ${name}` });
        await back.focus();
        await page.keyboard.press('Enter');
        await expect(page.getByRole('heading', { level: 2, name, exact: true })).toBeFocused();
      }
      await expect(page).toHaveURL(`/setups/${SETUP_ID}/geometry`);

      await page
        .getByRole('navigation', { name: 'Breadcrumb' })
        .getByRole('link', { name: 'Setups' })
        .click();
      await expect(page).toHaveURL('/setups');
    },
  );

  test(
    'REQ-SI-098: "Back" and "Next" stay in view on a step that is longer than the window',
    { tag: '@cross-browser' },
    async ({ page }) => {
      await page.setViewportSize({ width: 1280, height: 500 });
      await stubSetupApi(page, referenceCase());
      await page.goto(`/setups/${SETUP_ID}/loads`);
      const next = footer(page).getByRole('link', { name: 'Next: Interactions' });
      // The step is longer than the window: its heading and its end cannot both be in view.
      // Polled, because the step renders after the setup has loaded (failed once in WebKit).
      await expect
        .poll(() =>
          page.evaluate(() => document.documentElement.scrollHeight > window.innerHeight + 200),
        )
        .toBe(true);
      await expect(next).toBeInViewport({ ratio: 1 });
      await page.mouse.wheel(0, 300);
      await expect(next).toBeInViewport({ ratio: 1 });
    },
  );

  test('REQ-SI-099: without a geometry "Next" is not available and says why', async ({ page }) => {
    await stubSetupApi(page, { exists: true, name: 'New setup' });
    await page.goto(`/setups/${SETUP_ID}/geometry`);
    await expect(footer(page).getByRole('link', { disabled: false })).toHaveCount(0);
    // Announced as an unavailable link (REQ-SI-095, review of pull request 57).
    await expect(footer(page).getByRole('link', { disabled: true })).toHaveText('Next: Materials');
    await expect(footer(page)).toContainText('Upload a geometry first.');
  });

  test('REQ-SI-102: a setup that is not ready offers the first thing to fix', async ({ page }) => {
    await stubSetupApi(page, { exists: true, name: 'Seal', hasGeometry: true, filename: 'a.step' });
    await page.goto(`/setups/${SETUP_ID}/readiness`);
    await page.getByRole('link', { name: 'Fix: Materials' }).click();
    await expect(page).toHaveURL(`/setups/${SETUP_ID}/materials`);
  });
});
