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
    await expect(page).toHaveURL('/setups'); // the start page
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Setups');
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

/**
 * A backend stand-in that remembers whether the browser is signed in: sign-in and sign-out
 * change the state and `GET /api/v1/auth/session` reports it. With `'ended'`, the first
 * password change answers 401, as if the session had ended on the server meanwhile.
 */
async function stubBackend(page: Page, passwordAnswer: 'ok' | 'ended' = 'ok') {
  const state = { signedIn: true, passwordCalls: 0 };
  await page.route(SESSION_URL, (route) => {
    const method = route.request().method();
    if (method === 'POST') {
      state.signedIn = true;
      return route.fulfill({ json: sessionBody() });
    }
    if (method === 'DELETE') {
      state.signedIn = false;
      return route.fulfill({ status: 204 });
    }
    return state.signedIn
      ? route.fulfill({ json: sessionBody() })
      : route.fulfill(problem(401, 'Not authenticated', 'Sign in to use this endpoint.'));
  });
  await page.route('**/api/v1/auth/password', (route) => {
    state.passwordCalls++;
    if (passwordAnswer === 'ended' && state.passwordCalls === 1) {
      state.signedIn = false;
      return route.fulfill(problem(401, 'Not authenticated', 'Sign in to use this endpoint.'));
    }
    return route.fulfill({ status: 204 });
  });
  return state;
}

async function fillChangePassword(page: Page): Promise<void> {
  await page.getByLabel('Current password').fill('a-long-password-1');
  await page.getByLabel('New password', { exact: true }).fill('another-long-password-2');
  await page.getByLabel('Repeat new password').fill('another-long-password-2');
  await page.getByRole('button', { name: 'Change password' }).click();
}

test.describe('US3: stay signed in, sign out and change password', () => {
  test('REQ-AU-020: reloading 10 times stays signed in', async ({ page }) => {
    await stubBackend(page);
    await page.goto('/');
    for (let i = 0; i < 10; i++) {
      await page.reload();
      await expect(page.getByRole('heading', { level: 1 })).toHaveText('Setups');
    }
    await expect(page).toHaveURL('/setups');
  });

  test('REQ-AU-033: the toolbar shows the display name', async ({ page }) => {
    await stubBackend(page);
    await page.goto('/');
    await expect(page.getByRole('button', { name: 'Anna Example' })).toBeVisible();
  });

  test('REQ-AU-034: signing out shows the sign-in screen', async ({ page }) => {
    const state = await stubBackend(page);
    await page.goto('/');
    await page.getByRole('button', { name: 'Anna Example' }).click();
    await page.getByRole('menuitem', { name: 'Sign out' }).click();
    await expect(page).toHaveURL('/sign-in');
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Sign in');
    await expect(page.getByRole('button', { name: 'Anna Example' })).toHaveCount(0);
    expect(state.signedIn).toBe(false);

    await page.goto('/setups');
    await expect(page).toHaveURL('/sign-in?returnUrl=%2Fsetups');
  });

  test('REQ-AU-032: a 401 during use leads to sign-in and back to the same page', async ({
    page,
  }) => {
    await stubBackend(page, 'ended');
    await page.goto('/account/password');
    await fillChangePassword(page);
    await expect(page).toHaveURL('/sign-in?returnUrl=%2Faccount%2Fpassword');
    await signIn(page);
    await expect(page).toHaveURL('/account/password');
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Change password');
  });

  test('REQ-AU-037: change password from the account menu', async ({ page }) => {
    const state = await stubBackend(page);
    await page.goto('/');
    await page.getByRole('button', { name: 'Anna Example' }).click();
    await page.getByRole('menuitem', { name: 'Change password' }).click();
    await expect(page).toHaveURL('/account/password');
    await expect(page).toHaveTitle('Change password · FEBio Web Platform');
    await fillChangePassword(page);
    await expect(page.getByRole('alert')).toHaveText(
      'Your password has been changed. You stay signed in here; other devices have been signed out.',
    );
    expect(state.passwordCalls).toBe(1);
  });

  for (const theme of ['light', 'dark'] as const) {
    test(`REQ-AU-036: the change-password screen has no axe violations in ${theme} theme`, async ({
      page,
    }) => {
      await stubBackend(page);
      await presetPreference(page, theme);
      await page.goto('/account/password');
      await fillChangePassword(page);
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
});
