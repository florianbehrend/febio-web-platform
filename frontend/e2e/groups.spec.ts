import { expect, test } from '@playwright/test';
import {
  StubAccount,
  presetPreference,
  shownTheme,
  stubSignedIn,
  violationsOnceSettled,
} from './helpers';
import { oRingTeam, stubGroupApi } from './group-api-stub';
import { O_RING_TEAM, referenceCase, stubSetupApi } from './setup-api-stub';

const BERT: StubAccount = { sign_in_name: 'bert@example.com', display_name: 'Bert Example' };
const PAGE = `/groups/${O_RING_TEAM.id}`;

test.describe('US2: groups', () => {
  test(
    'REQ-GR-077: create a group from the Groups screen',
    { tag: '@cross-browser' },
    async ({ page }) => {
      await stubSignedIn(page);
      await stubSetupApi(page);
      await stubGroupApi(page, [oRingTeam()]);
      await page.goto('/setups');
      await page.getByRole('link', { name: 'Groups', exact: true }).click();
      await expect(page.getByRole('region', { name: 'My groups' })).toContainText('3 members');

      await page.getByRole('button', { name: 'Create group' }).click();
      const dialog = page.getByRole('dialog');
      await dialog.getByLabel('Name').fill('o-ring TEAM');
      await dialog.getByRole('button', { name: 'Create' }).click();
      await expect(dialog).toContainText('A group named “o-ring TEAM” already exists.');
      expect(await violationsOnceSettled(page)).toEqual([]);
      await dialog.getByLabel('Name').fill('Materials team');
      await dialog.getByRole('button', { name: 'Create' }).click();

      await expect(page.getByRole('heading', { level: 1 })).toHaveText('Materials team');
      await expect(page.getByRole('row', { name: /Anna Example/ })).toContainText('Manager');
    },
  );

  test(
    'REQ-GR-078, REQ-GR-081, REQ-GR-007: a manager adds Clara, names her manager and leaves',
    { tag: '@cross-browser' },
    async ({ page }) => {
      await stubSignedIn(page);
      await stubSetupApi(page);
      await stubGroupApi(page, [oRingTeam()]);
      await page.goto(PAGE);
      const leave = async () => {
        await page.getByRole('button', { name: 'Leave group' }).click();
        await page.getByRole('dialog').getByRole('button', { name: 'Leave group' }).click();
      };
      await leave();
      await expect(page.getByRole('alert')).toHaveText(
        'Name another manager first, or delete the group.',
      );

      await page.getByRole('button', { name: 'Add member' }).click();
      const dialog = page.getByRole('dialog');
      await expect(dialog.getByRole('checkbox')).toHaveCount(1);
      await dialog.getByRole('searchbox').fill('cla');
      await dialog.getByLabel('Clara Example').check();
      await dialog.getByRole('button', { name: 'Add', exact: true }).click();
      await expect(dialog).toHaveCount(0);
      await page.getByRole('button', { name: 'Make manager: Clara Example' }).click();
      await expect(page.getByRole('row', { name: /Clara Example/ })).toContainText('Manager');

      await leave();
      await expect(page.getByRole('row', { name: /Anna Example/ })).toHaveCount(0);
      await expect(page.locator('app-group-page').getByRole('button')).toHaveCount(0);
    },
  );

  test('REQ-GR-079: deleting a group says what is no longer shared', async ({ page }) => {
    await stubSignedIn(page);
    await stubSetupApi(page, { ...referenceCase(), sharedWith: [O_RING_TEAM] });
    await stubGroupApi(page, [oRingTeam()]);
    await page.goto(PAGE);
    await page.getByRole('button', { name: 'Delete group' }).click();
    const dialog = page.getByRole('dialog');
    await expect(dialog).toContainText('1 setup will no longer be shared with it.');
    expect(await violationsOnceSettled(page)).toEqual([]);
    await dialog.getByRole('button', { name: 'Delete' }).click();
    await expect(page).toHaveURL(/\/groups$/);
    await expect(page.getByRole('region', { name: 'My groups' })).toContainText(
      'You are not in any group yet.',
    );
  });

  for (const theme of ['light', 'dark'] as const) {
    test(
      `REQ-GR-082: groups screens pass axe in light and dark theme (${theme})`,
      { tag: '@cross-browser' },
      async ({ page }) => {
        await presetPreference(page, theme);
        await stubSignedIn(page);
        const shared = { ...referenceCase(), sharedWith: [O_RING_TEAM] };
        await stubSetupApi(page, shared);
        await stubGroupApi(page, [oRingTeam()]);
        await page.goto('/groups');
        await expect(page.getByRole('link', { name: 'O-ring team' })).toBeVisible();
        expect(await shownTheme(page)).toBe(theme);
        expect(await violationsOnceSettled(page)).toEqual([]);

        await page.getByRole('link', { name: 'O-ring team' }).click();
        await expect(page.getByRole('row', { name: /O-ring reference/ })).toBeVisible();
        await expect(page.getByRole('row', { name: /Emil Example/ })).toContainText('Deactivated');
        expect(await violationsOnceSettled(page)).toEqual([]);

        await page.getByRole('button', { name: 'Add member' }).click();
        await expect(page.getByRole('dialog').getByRole('checkbox')).toHaveCount(1);
        expect(await violationsOnceSettled(page)).toEqual([]);
        await page.keyboard.press('Escape');
        await expect(page.getByRole('dialog')).toHaveCount(0);

        await page.getByRole('button', { name: 'Share with this group' }).click();
        await expect(page.getByRole('dialog')).toContainText('All your setups are shared');
        expect(await violationsOnceSettled(page)).toEqual([]);
      },
    );
  }

  test('REQ-GR-082: the group page fits a phone without scrolling the page sideways', async ({
    page,
  }) => {
    await page.setViewportSize({ width: 375, height: 667 });
    await stubSignedIn(page, BERT);
    await stubSetupApi(
      page,
      {
        ...referenceCase(),
        owner: 'Anna Example',
        mine: false,
        member: true,
        sharedWith: [O_RING_TEAM],
      },
      BERT.display_name,
    );
    await stubGroupApi(page, [oRingTeam()], BERT);
    await page.goto(PAGE);
    await expect(page.getByRole('button', { name: 'Leave group' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Add member' })).toHaveCount(0);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBe(0);
  });
});
