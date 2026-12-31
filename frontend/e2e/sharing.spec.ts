import { expect, test } from '@playwright/test';
import { StubAccount, presetPreference, stubSignedIn, violationsOnceSettled } from './helpers';
import { oRingTeam, stubGroupApi } from './group-api-stub';
import { O_RING_TEAM, SETUP_ID, referenceCase, stubSetupApi } from './setup-api-stub';

const BERT: StubAccount = { sign_in_name: 'bert@example.com', display_name: 'Bert Example' };
/** Anna's setup as Bert, a member of the O-ring team, sees it. */
const SHARED = {
  ...referenceCase(),
  owner: 'Anna Example',
  mine: false,
  member: true,
  sharedWith: [O_RING_TEAM],
};

test.describe('US3: a shared setup', () => {
  for (const theme of ['light', 'dark'] as const) {
    test(
      `REQ-GR-073: Anna shares a setup with O-ring team (${theme})`,
      { tag: '@cross-browser' },
      async ({ page }) => {
        await presetPreference(page, theme);
        await stubSignedIn(page);
        await stubSetupApi(page, referenceCase());
        await stubGroupApi(page, [oRingTeam()]);
        await page.goto('/setups');
        await page.getByRole('button', { name: 'Share O-ring reference' }).click();
        const dialog = page.getByRole('dialog');
        await dialog.getByRole('checkbox', { name: 'O-ring team' }).check();
        expect(await violationsOnceSettled(page)).toEqual([]);
        await dialog.getByRole('button', { name: 'Save' }).click();
        await expect(page.getByRole('row', { name: /O-ring reference/ })).toContainText(
          'Shared with: O-ring team',
        );
        expect(await violationsOnceSettled(page)).toEqual([]);

        // And takes it back from the header of the setup.
        await page.goto(`/setups/${SETUP_ID}/geometry`);
        const head = page.locator('app-setup-workspace header.head');
        await expect(head).toContainText('Shared with: O-ring team');
        expect(await violationsOnceSettled(page)).toEqual([]);
        await page.getByRole('button', { name: 'Share setup' }).click();
        await dialog.getByRole('checkbox', { name: 'O-ring team' }).uncheck();
        await dialog.getByRole('button', { name: 'Save' }).click();
        await expect(head).not.toContainText('Shared with');
      },
    );
  }

  test('REQ-GR-073: without a group the dialog leads to creating one', async ({ page }) => {
    await stubSignedIn(page);
    await stubSetupApi(page, referenceCase());
    await stubGroupApi(page, []);
    await page.goto(`/setups/${SETUP_ID}/geometry`);
    await page.getByRole('button', { name: 'Share setup' }).click();
    await page.getByRole('dialog').getByRole('link', { name: 'Create a group' }).click();
    await expect(page).toHaveURL(/\/groups$/);
    await expect(page.getByRole('dialog')).toHaveCount(0);
  });

  test(
    'REQ-GR-072: Bert edits the shared setup and is offered no delete or share',
    { tag: '@cross-browser' },
    async ({ page }) => {
      await stubSignedIn(page, BERT);
      await stubSetupApi(page, SHARED, BERT.display_name);
      await stubGroupApi(page, [oRingTeam()], BERT);
      await page.goto('/setups');
      // REQ-GR-070: listed without "Show everyone's".
      const row = page.getByRole('row', { name: /O-ring reference/ });
      await expect(row).toContainText('Anna Example');
      await expect(row.getByRole('button')).toHaveCount(2);
      await expect(row.getByRole('button', { name: /^(Delete|Share)/ })).toHaveCount(0);

      await row.getByRole('link').click();
      await expect(page.locator('[data-read-only]')).toHaveCount(0);
      await expect(page.getByRole('button', { name: 'Share setup' })).toHaveCount(0);
      await page.getByRole('button', { name: 'Rename setup' }).click();
      const dialog = page.getByRole('dialog');
      await dialog.getByLabel('Name').fill('O-ring by Bert');
      await dialog.getByRole('button', { name: 'Rename' }).click();
      await expect(page.getByRole('heading', { level: 1 })).toHaveText('O-ring by Bert');
      await expect(page.locator('app-last-changed')).toContainText('Bert Example');
    },
  );

  test('REQ-GR-076: a member who lost access sees the refusal and a read-only setup', async ({
    page,
  }) => {
    await stubSignedIn(page, BERT);
    const { state } = await stubSetupApi(page, SHARED, BERT.display_name);
    await page.goto(`/setups/${SETUP_ID}/geometry`);
    await expect(page.getByLabel('Name of part Housing')).toBeEnabled();
    Object.assign(state, { member: false, sharedWith: [] });
    await page.getByRole('button', { name: 'Rename setup' }).click();
    const dialog = page.getByRole('dialog');
    await dialog.getByLabel('Name').fill('Too late');
    await dialog.getByRole('button', { name: 'Rename' }).click();
    await expect(dialog.getByRole('alert')).toContainText('Only the owner of this setup');
    await dialog.getByRole('button', { name: 'Cancel' }).click();
    await expect(page.locator('[data-read-only]')).toContainText(
      'This setup belongs to Anna Example.',
    );
  });
});
