import AxeBuilder from '@axe-core/playwright';
import { Page, expect, test } from '@playwright/test';
import {
  SESSION_URL,
  presetPreference,
  problem,
  sessionBody,
  shownTheme,
  stubSignedOut,
} from './helpers';

/** Answers the sign-in request; the GET stays with `stubSignedOut`. */
async function stubSignIn(page: Page, answer: 'ok' | 'wrong'): Promise<void> {
  await page.route(SESSION_URL, (route) => {
    if (route.request().method() !== 'POST') {
      return route.fallback();
    }
    return answer === 'ok'
      ? route.fulfill({ json: sessionBody() })
      : route.fulfill(problem(401, 'Sign-in failed', 'The sign-in name or password is incorrect.'));
  });
}

async function signIn(page: Page): Promise<void> {
  await page.getByLabel('Sign-in name').fill('anna@example.com');
  await page.getByLabel('Password', { exact: true }).fill('a-long-password-1');
  await page.getByRole('button', { name: 'Sign in' }).click();
}

test.describe('US1: sign in before using the platform', () => {
  test.beforeEach(async ({ page }) => {
    await stubSignedOut(page);
  });

  test('REQ-AU-030: opening /some/deep/link signed out shows the sign-in screen', async ({
    page,
  }) => {
    await page.goto('/some/deep/link');
    await expect(page).toHaveURL('/sign-in?returnUrl=%2Fsome%2Fdeep%2Flink');
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Sign in');
    await expect(page).toHaveTitle('Sign in · FEBio Web Platform');
  });

  test('REQ-AU-031: after signing in the deep link is shown (here: the not-found view)', async ({
    page,
  }) => {
    await stubSignIn(page, 'ok');
    await page.goto('/some/deep/link');
    await signIn(page);
    await expect(page).toHaveURL('/some/deep/link');
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Page not found');
  });

  test('REQ-AU-031: returnUrl=//evil.example leads to the start page', async ({ page }) => {
    await stubSignIn(page, 'ok');
    await page.goto('/sign-in?returnUrl=%2F%2Fevil.example');
    await signIn(page);
    await expect(page).toHaveURL('/');
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Design foundation');
  });

  test('REQ-AU-002: wrong credentials show the non-revealing message', async ({ page }) => {
    await stubSignIn(page, 'wrong');
    await page.goto('/sign-in');
    await signIn(page);
    await expect(page.getByRole('alert')).toHaveText('The sign-in name or password is incorrect.');
    await expect(page.getByLabel('Password', { exact: true })).toHaveValue('');
    await expect(page.getByLabel('Sign-in name')).toHaveValue('anna@example.com');
  });

  for (const theme of ['light', 'dark'] as const) {
    test(`REQ-AU-036: the sign-in screen has no axe violations in ${theme} theme`, async ({
      page,
    }) => {
      await stubSignIn(page, 'wrong');
      await presetPreference(page, theme);
      await page.goto('/sign-in');
      // Include the error message in the check.
      await signIn(page);
      await expect(page.getByRole('alert')).not.toBeEmpty();
      expect(await shownTheme(page)).toBe(theme);

      const results = await new AxeBuilder({ page })
        .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
        .analyze();
      const summary = results.violations.map((v) => ({
        rule: v.id,
        nodes: v.nodes.map((n) => n.target.join(' ')),
      }));
      expect(summary).toEqual([]);
    });
  }

  test('REQ-AU-036: the theme toggle works on the sign-in screen', async ({ page }) => {
    await page.emulateMedia({ colorScheme: 'light' });
    await page.goto('/sign-in');
    await page
      .getByRole('radiogroup', { name: 'Colour theme' })
      .getByRole('radio', { name: 'Dark' })
      .click();
    expect(await shownTheme(page)).toBe('dark');
  });
});
