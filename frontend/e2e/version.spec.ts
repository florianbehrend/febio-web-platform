import { expect, test } from '@playwright/test';
import { ANNA, stubSignedIn, wcagViolations } from './helpers';
import {
  SETUP_ID,
  SetupApiStub,
  changedInTheMeantime,
  referenceCase,
  stubSetupApi,
} from './setup-api-stub';

/** Two people work on one setup (spec 011, User Story 1). The stub checks `If-Match`. */
const TODAY = () => {
  const at = new Date();
  at.setHours(0, 2, 0, 0);
  return at.toISOString();
};

test.describe('US1: nobody overwrites a change they have not seen', () => {
  let stub: SetupApiStub;

  test.beforeEach(async ({ page }) => {
    await stubSignedIn(page, ANNA);
    stub = await stubSetupApi(page, { ...referenceCase(), lastChangedBy: 'Bert Example' });
  });

  test(
    'REQ-GR-075: a stale save shows the banner and keeps the typed values',
    { tag: '@cross-browser' },
    async ({ page }) => {
      await page.goto(`/setups/${SETUP_ID}/mesh`);
      const size = page.locator('app-mesh-step input').first();
      await expect(size).toHaveValue('0.4');
      changedInTheMeantime(stub.state, 'Bert Example', TODAY());
      stub.state.name = 'Renamed by Bert';

      await size.fill('0.33');
      await size.press('Enter');
      const banner = page.locator('app-stale-version-banner').getByRole('alert');
      await expect(banner).toContainText(
        'Bert Example changed this setup at 00:02. Your change was not saved.',
      );
      await expect(banner).toBeFocused();
      await expect(size).toHaveValue('0.33');
      await expect(size).toBeEditable();
      expect(stub.state.parts[0].max_mesh_size_mm).toBe(0.4);
      expect(await wcagViolations(page)).toEqual([]);

      await banner.getByRole('button', { name: 'Discard my changes and reload' }).click();
      await expect(banner).toHaveCount(0);
      await expect(page.getByRole('heading', { level: 1 })).toHaveText('Renamed by Bert');
      await expect(size).toHaveValue('0.4');

      // On the version they have now seen, the same change is saved.
      await size.fill('0.33');
      await size.press('Enter');
      await expect.poll(() => stub.state.parts[0].max_mesh_size_mm).toBe(0.33);
      await expect(banner).toHaveCount(0);
    },
  );

  test('REQ-GR-083: leaving two fields in a row is never refused', async ({ page }) => {
    const refused: number[] = [];
    page.on('response', (response) => {
      if ([412, 428].includes(response.status())) {
        refused.push(response.status());
      }
    });
    await page.goto(`/setups/${SETUP_ID}/mesh`);
    const sizes = page.locator('app-mesh-step input');
    await sizes.nth(0).fill('0.31');
    await sizes.nth(1).fill('0.32');
    await sizes.nth(2).fill('0.12');
    await sizes.nth(2).press('Enter');
    await expect
      .poll(() => stub.state.parts.map((part) => part.max_mesh_size_mm))
      .toEqual([0.31, 0.32, 0.12]);
    expect(refused).toEqual([]);
    await expect(page.locator('app-stale-version-banner')).toHaveCount(0);
  });

  test('REQ-GR-074: the workspace header shows "Last changed by"', async ({ page }) => {
    await page.goto(`/setups/${SETUP_ID}/geometry`);
    await expect(page.locator('app-last-changed')).toContainText(
      /Last changed by Bert Example, 3 Dec 2026, \d\d:\d\d/,
    );
    expect(await wcagViolations(page)).toEqual([]);
  });

  test('REQ-GR-075: a stale save in the material dialog shows the banner', async ({ page }) => {
    await page.goto('/materials');
    await page.getByRole('button', { name: 'Copy Steel' }).click();
    await page.getByRole('button', { name: 'Edit Steel copy' }).click();
    const copy = stub.state.materials.find((material) => material.name === 'Steel copy')!;
    Object.assign(copy, {
      version: copy.version + 1,
      last_changed_by: 'Bert Example',
      last_changed_by_me: false,
      last_changed_at: TODAY(),
    });

    const dialog = page.getByRole('dialog');
    await dialog.getByLabel('Density').fill('7800');
    await dialog.getByRole('button', { name: 'Save' }).click();
    const banner = dialog.locator('app-stale-version-banner').getByRole('alert');
    await expect(banner).toContainText('Bert Example changed this material at 00:02.');
    await expect(banner).toBeFocused();
    await expect(dialog.getByLabel('Density')).toHaveValue('7800');
    expect(await wcagViolations(page)).toEqual([]);

    await banner.getByRole('button', { name: 'Discard my changes and reload' }).click();
    await expect(dialog).toHaveCount(0);
    await expect(page.getByRole('row', { name: /Steel copy/ })).toContainText(
      'Last changed by Bert Example, 00:02',
    );
  });
});
