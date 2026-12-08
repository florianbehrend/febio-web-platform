import { expect, test } from '@playwright/test';
import { StubAccount, presetPreference, shownTheme, stubSignedIn, wcagViolations } from './helpers';
import { SETUP_ID, referenceCase, stubSetupApi } from './setup-api-stub';

/** Bert looks at Anna's setup (spec 006, User Story 2). */
const BERT: StubAccount = { sign_in_name: 'bert@example.com', display_name: 'Bert Example' };
const ANNAS_SETUP = { ...referenceCase(), owner: 'Anna Example', mine: false };
const STEPS = ['geometry', 'materials', 'loads', 'interactions', 'mesh', 'readiness'];

test.describe("US2: another user's setup is read-only", () => {
  test.beforeEach(async ({ page }) => {
    await stubSignedIn(page, BERT);
    await stubSetupApi(page, ANNAS_SETUP, BERT.display_name);
  });

  test(
    "REQ-OW-032, REQ-OW-035, REQ-OW-036: the list shows Anna's setup only with the switch on",
    { tag: '@cross-browser' },
    async ({ page }) => {
      await page.goto('/setups');
      await expect(page.locator('[data-no-own-items]')).toContainText(
        'You have no setups of your own yet',
      );
      await expect(page.getByRole('link', { name: 'O-ring reference' })).toHaveCount(0);

      await page.getByRole('switch', { name: "Show everyone's" }).click();
      const row = page.getByRole('row', { name: /O-ring reference/ });
      await expect(row).toContainText('Anna Example');
      await expect(row.getByRole('button')).toHaveCount(1);
      await expect(row.getByRole('button', { name: 'Duplicate O-ring reference' })).toBeVisible();
      expect(await wcagViolations(page)).toEqual([]);
    },
  );

  test(
    'REQ-OW-033: the workspace is read-only, names the owner and has no axe violations',
    { tag: '@cross-browser' },
    async ({ page }) => {
      await page.goto(`/setups/${SETUP_ID}/loads`);
      const banner = page.locator('[data-read-only]');
      await expect(banner).toContainText('This setup belongs to Anna Example.');
      await expect(page.getByRole('button', { name: 'Rename setup' })).toHaveCount(0);
      await expect(page.locator('app-loads-step [data-part]')).toHaveCount(3);
      // The fixation checkboxes stay focusable and are disabled with aria-disabled.
      await expect(
        page.locator('app-loads-step input:enabled:not([aria-disabled="true"])'),
      ).toHaveCount(0);
      await expect(page.locator('app-loads-step select:enabled')).toHaveCount(0);
      // mat-select is not a native control: the disabled fieldset does not reach it.
      await expect(
        page.locator('app-loads-step mat-select:not([aria-disabled="true"])'),
      ).toHaveCount(0);
      await expect(page.getByRole('button', { name: /^Remove/ })).toHaveCount(0);
      // Part selection still works.
      const option = page.getByRole('listbox', { name: 'Parts' }).getByRole('option').nth(2);
      await option.click();
      await expect(option).toHaveAttribute('aria-selected', 'true');
      expect(await wcagViolations(page)).toEqual([]);

      await page.getByRole('link', { name: 'Interactions', exact: true }).click();
      await expect(page.getByLabel(/^Friction between/).first()).toBeDisabled();
      await expect(page.getByRole('button', { name: /Add contact|Delete contact/ })).toHaveCount(0);
      expect(await wcagViolations(page)).toEqual([]);
    },
  );

  // REQ-FE-011 and contracts/ui-screens.md (Tests): every step, read-only, in both themes.
  for (const theme of ['light', 'dark'] as const) {
    for (const step of STEPS) {
      test(
        `REQ-OW-033, REQ-FE-011: the read-only ${step} step has no axe violations (${theme})`,
        { tag: '@cross-browser' },
        async ({ page }) => {
          await presetPreference(page, theme);
          await page.goto(`/setups/${SETUP_ID}/${step}`);
          await expect(page.locator('[data-read-only]')).toContainText('Anna Example');
          await expect(page.locator('app-model-viewer')).toHaveAttribute('data-loaded', 'true', {
            timeout: 20_000,
          });
          expect(await shownTheme(page)).toBe(theme);
          expect(await wcagViolations(page)).toEqual([]);
        },
      );
    }
  }

  test('REQ-OW-003, REQ-OW-033: Duplicate opens an own copy that can be changed', async ({
    page,
  }) => {
    await page.goto(`/setups/${SETUP_ID}/geometry`);
    await page.locator('[data-read-only]').getByRole('button', { name: 'Duplicate' }).click();
    await expect(page).toHaveURL(/\/setups\/11111111-1111-4111-8111-000000000001\/geometry$/);
    await expect(page.locator('[data-read-only]')).toHaveCount(0);
    await expect(page.getByRole('button', { name: 'Rename setup' })).toBeVisible();
    await expect(page.getByLabel('Name of part Housing')).toBeEnabled();

    await page.goto('/setups');
    const copy = page.getByRole('row', { name: /O-ring reference copy/ });
    await expect(copy).toContainText('Bert Example');
    await expect(copy.getByRole('button', { name: 'Delete O-ring reference copy' })).toBeVisible();
  });
});
