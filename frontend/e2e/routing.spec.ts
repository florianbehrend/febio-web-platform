import { expect, test } from '@playwright/test';
import { stubSignedIn } from './helpers';
import { stubSetupApi } from './setup-api-stub';

test.describe('US3: bookmarks and reloads work', () => {
  test.beforeEach(async ({ page }) => {
    await stubSignedIn(page);
    await stubSetupApi(page);
  });

  test('REQ-FE-010: opening an unknown URL directly shows the app not-found view', async ({
    page,
  }) => {
    const response = await page.goto('/does/not/exist');
    expect(response?.status()).toBe(200);
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Page not found');

    await page.getByRole('link', { name: 'Back to start' }).click();
    await expect(page).toHaveURL('/setups'); // the start page (spec 003 ui-screens.md)
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Setups');
  });

  test('REQ-FE-010: a missing static asset is a 404, not the app page', async ({ request }) => {
    const response = await request.get('/does-not-exist.js');
    expect(response.status()).toBe(404);
  });

  test('REQ-FE-010: reloading a route keeps it', async ({ page }) => {
    await page.goto('/some/deep/link');
    await page.reload();
    await expect(page).toHaveURL('/some/deep/link');
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Page not found');
  });
});
