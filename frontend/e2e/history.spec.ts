import { expect, test } from '@playwright/test';
import { ANNA, stubSignedIn, violationsOnceSettled } from './helpers';
import {
  SETUP_ID,
  SetupApiStub,
  changedInTheMeantime,
  historyEntry,
  referenceCase,
  stubSetupApi,
} from './setup-api-stub';

/** Who changed what in a shared setup (spec 014, User Stories 1 and 2). */
const meshSize = (old: number, now: number) => ({
  field: 'part.mesh_size',
  subject: { part: 'Housing' },
  old,
  new: now,
  unit: 'mm',
});

test.describe('US1: see what changed in a setup', () => {
  test.beforeEach(async ({ page }) => {
    await stubSignedIn(page, ANNA);
    await stubSetupApi(page, {
      ...referenceCase(),
      version: 3,
      history: [
        historyEntry({
          version: 3,
          changed_by: 'Bert Example',
          changed_by_deactivated: true,
          changes: [
            {
              field: 'part.movement',
              subject: { part: 'Housing' },
              old: null,
              new: { x: 0, y: -4, z: 0 },
              unit: 'mm',
            },
          ],
        }),
        historyEntry({
          version: 2,
          kind: 'geometry_imported',
          source: 'processing',
          changes: [
            { field: 'geometry.file', subject: {}, old: null, new: 'assembly.step', unit: null },
            { field: 'geometry.parts', subject: {}, old: 0, new: 3, unit: null },
          ],
        }),
        historyEntry({ kind: 'created' }),
      ],
    });
    await page.goto(`/setups/${SETUP_ID}/geometry`);
  });

  test('REQ-CH-070: History opens from the action and from "last changed by"', async ({ page }) => {
    const panel = page.getByRole('dialog', { name: 'History of O-ring reference' });
    for (const opener of [
      page.getByRole('button', { name: 'History', exact: true }),
      page.getByRole('button', { name: /^Last changed by/ }),
    ]) {
      await opener.click();
      await expect(panel.getByRole('listitem').first()).toContainText(
        'Movement of Housing: not set → 4 mm in −y',
      );
      await expect(panel.getByRole('listitem').first()).toContainText('Bert Example (deactivated)');
      await expect(panel.getByRole('listitem').nth(1)).toContainText('by processing');
      await page.keyboard.press('Escape');
      await expect(panel).toHaveCount(0);
      await expect(opener).toBeFocused();
    }
  });

  test('REQ-CH-076: the history panel is keyboard reachable and has no axe violations', async ({
    page,
  }) => {
    await page.getByRole('button', { name: 'History', exact: true }).focus();
    await page.keyboard.press('Enter');
    const panel = page.getByRole('dialog');
    await expect(panel).toBeFocused();
    await expect(panel.getByRole('listitem')).toHaveCount(2);
    expect(await violationsOnceSettled(page)).toEqual([]);

    await page.keyboard.press('Tab');
    await expect(panel.getByRole('region')).toBeFocused();
    await page.keyboard.press('Tab');
    await expect(panel.getByRole('button', { name: 'Show older changes' })).toBeFocused();
    await page.keyboard.press('Enter');
    await expect(panel.getByRole('listitem')).toHaveCount(3);
    await expect(panel.getByRole('listitem').last()).toBeFocused();
    await expect(panel.getByRole('listitem').last()).toContainText('Created');
    await expect(panel).toContainText('This is the oldest entry.');
    expect(await violationsOnceSettled(page)).toEqual([]);
  });
});

test.describe('US2: see what changed since my version', () => {
  let stub: SetupApiStub;

  test.beforeEach(async ({ page }) => {
    await stubSignedIn(page, ANNA);
    stub = await stubSetupApi(page, referenceCase());
  });

  test("REQ-CH-074: a refused save shows the colleague's change", async ({ page }) => {
    await page.goto(`/setups/${SETUP_ID}/mesh`);
    const size = page.locator('app-mesh-step input').first();
    await expect(size).toHaveValue('0.4');
    changedInTheMeantime(stub.state, 'Bert Example', new Date().toISOString(), [
      meshSize(0.4, 0.25),
    ]);
    stub.state.parts[0].max_mesh_size_mm = 0.25;

    await size.fill('0.33');
    await size.press('Enter');
    const show = page.getByRole('button', { name: 'Show what changed' });
    await show.click();
    const panel = page.getByRole('dialog', { name: 'Changes since you opened this setup' });
    await expect(panel.getByRole('listitem')).toHaveCount(1);
    await expect(panel).toContainText('Maximum mesh size of Housing: 0.4 mm → 0.25 mm');
    await expect(panel).toContainText('just now');
    expect(await violationsOnceSettled(page)).toEqual([]);

    await page.keyboard.press('Escape');
    await expect(show).toBeFocused();
    await expect(size).toHaveValue('0.33');
  });
});
