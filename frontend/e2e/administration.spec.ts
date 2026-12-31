import { Page, Route, expect, test } from '@playwright/test';
import {
  SESSION_URL,
  StubAccount,
  presetPreference,
  problem,
  sessionBody,
  shownTheme,
  wcagViolations,
} from './helpers';
import { stubSetupApi } from './setup-api-stub';

/** An account as `adminListAccounts` returns it (spec 013, contracts/rest-api.md). */
interface AdminAccount {
  account_id: string;
  sign_in_name: string;
  display_name: string;
  is_active: boolean;
  is_administrator: boolean;
  must_change_password: boolean;
  temporary_password_expires_at: string | null;
  created_at: string;
  last_sign_in_at: string | null;
}

interface RecordEntry {
  entry_id: number;
  created_at: string;
  actor_kind: 'administrator' | 'server_command';
  actor_name: string | null;
  action: string;
  target_kind: string;
  target_name: string | null;
  details: Record<string, unknown>;
  outcome: 'done' | 'refused';
  reason: string | null;
}

const TEMPORARY_PASSWORD = 'a-temporary-password-1';
const OWN_PASSWORD = 'my-own-long-password-2';
const DAY = 24 * 3600 * 1000;

function account(name: string, change: Partial<AdminAccount> = {}): AdminAccount {
  const first = name.toLowerCase();
  return {
    account_id: `3f0c1b0e-0000-4000-8000-${first.padEnd(12, '0')}`,
    sign_in_name: `${first}@example.com`,
    display_name: `${name} Example`,
    is_active: true,
    is_administrator: false,
    must_change_password: false,
    temporary_password_expires_at: null,
    created_at: '2026-11-02T09:00:00Z',
    last_sign_in_at: '2026-12-01T08:30:00Z',
    ...change,
  };
}

const CARLA = account('Carla', { is_administrator: true });
const ANNA = account('Anna', { is_administrator: true });
const EMRE = account('Emre', { is_active: false });

function viewer(of: AdminAccount): StubAccount {
  return { sign_in_name: of.sign_in_name, display_name: of.display_name };
}

interface Backend {
  /** Who the session belongs to; null while signed out. */
  signedIn: AdminAccount | null;
  accounts: AdminAccount[];
  record: RecordEntry[];
  /** The temporary password of the signed-in account, which the new one must differ from. */
  temporaryPassword: string;
  /** Bodies of the requests that changed something, for checks. */
  calls: { method: string; path: string; body: unknown }[];
}

/**
 * A backend stand-in for the operations of spec 013, PR 1: the session with the two facts of
 * REQ-AD-008, the password change, the accounts and the record. Like the server, it decides
 * from its own state: `/admin` answers 403 "Not allowed" to an account without the role, and
 * every protected operation answers 403 `password_change_required` to an account that must
 * change its password (REQ-AD-007, REQ-AD-021).
 */
async function stubBackend(
  page: Page,
  signedIn: AdminAccount | null,
  accounts: AdminAccount[],
): Promise<Backend> {
  const state: Backend = {
    signedIn,
    accounts: accounts.map((a) => ({ ...a })),
    record: [
      {
        entry_id: 1,
        created_at: '2026-11-02T09:00:00Z',
        actor_kind: 'server_command',
        actor_name: null,
        action: 'administrator_granted',
        target_kind: 'account',
        target_name: 'Carla Example',
        details: {},
        outcome: 'done',
        reason: null,
      },
    ],
    temporaryPassword: TEMPORARY_PASSWORD,
    calls: [],
  };
  const current = () =>
    state.accounts.find((a) => a.sign_in_name === state.signedIn?.sign_in_name) ?? null;
  const session = () => {
    const who = current()!;
    return {
      ...sessionBody(viewer(who)),
      is_administrator: who.is_administrator,
      must_change_password: who.must_change_password,
    };
  };
  const mustChange = (route: Route) =>
    route.fulfill({
      status: 403,
      contentType: 'application/problem+json',
      body: JSON.stringify({
        type: 'about:blank',
        title: 'Password change required',
        status: 403,
        detail: 'Change your password to continue.',
        code: 'password_change_required',
      }),
    });
  const record = (action: string, target: AdminAccount) =>
    state.record.unshift({
      entry_id: state.record.length + 1,
      created_at: new Date().toISOString(),
      actor_kind: 'administrator',
      actor_name: current()!.display_name,
      action,
      target_kind: 'account',
      target_name: target.display_name,
      details: {},
      outcome: 'done',
      reason: null,
    });

  // The pages behind the start page and "Materials"; registered first, so the routes below win.
  await stubSetupApi(page, {}, signedIn?.display_name);
  await page.route(/\/api\/v1\/(setups|materials)(\/|$|\?)/, (route) =>
    current()?.must_change_password ? mustChange(route) : route.fallback(),
  );

  await page.route(SESSION_URL, (route) => {
    const method = route.request().method();
    if (method === 'POST') {
      const body = route.request().postDataJSON() as { sign_in_name: string };
      state.signedIn = state.accounts.find((a) => a.sign_in_name === body.sign_in_name) ?? null;
      return state.signedIn
        ? route.fulfill({ json: session() })
        : route.fulfill(problem(401, 'Sign-in failed'));
    }
    if (method === 'DELETE') {
      state.signedIn = null;
      return route.fulfill({ status: 204 });
    }
    return current()
      ? route.fulfill({ json: session() })
      : route.fulfill(problem(401, 'Not authenticated', 'Sign in to use this endpoint.'));
  });

  await page.route('**/api/v1/auth/password', (route) => {
    const body = route.request().postDataJSON() as { new_password: string };
    const who = current()!;
    if (who.must_change_password && body.new_password === state.temporaryPassword) {
      return route.fulfill({
        status: 422,
        contentType: 'application/problem+json',
        body: JSON.stringify({
          type: 'about:blank',
          title: 'Unprocessable Content',
          status: 422,
          errors: [
            {
              field: 'new_password',
              message: 'The new password must differ from the temporary password.',
            },
          ],
        }),
      });
    }
    who.must_change_password = false;
    who.temporary_password_expires_at = null;
    return route.fulfill({ status: 204 });
  });

  await page.route('**/api/v1/admin/**', (route) => {
    const request = route.request();
    const method = request.method();
    const path = new URL(request.url()).pathname.replace('/api/v1/admin/', '');
    const who = current();
    if (!who) {
      return route.fulfill(problem(401, 'Not authenticated', 'Sign in to use this endpoint.'));
    }
    if (who.must_change_password) {
      return mustChange(route);
    }
    if (!who.is_administrator) {
      return route.fulfill({
        status: 403,
        contentType: 'application/problem+json',
        body: JSON.stringify({
          type: 'about:blank',
          title: 'Not allowed',
          status: 403,
          detail: 'Only an administrator may do this.',
          code: 'not_administrator',
        }),
      });
    }
    if (method !== 'GET') {
      state.calls.push({ method, path, body: request.postDataJSON() as unknown });
    }
    if (path === 'record') {
      return route.fulfill({ json: { entries: state.record, next_cursor: null } });
    }
    if (path === 'accounts' && method === 'GET') {
      const sorted = [...state.accounts].sort((a, b) =>
        a.sign_in_name.localeCompare(b.sign_in_name),
      );
      return route.fulfill({ json: sorted });
    }
    if (path === 'accounts') {
      const body = request.postDataJSON() as {
        sign_in_name: string;
        display_name: string;
        temporary_password: string;
      };
      if (body.temporary_password.length < 12) {
        return route.fulfill({
          status: 422,
          contentType: 'application/problem+json',
          body: JSON.stringify({
            type: 'about:blank',
            title: 'Unprocessable Content',
            status: 422,
            errors: [
              {
                field: 'body.temporary_password',
                message: 'The password must have at least 12 characters.',
              },
            ],
          }),
        });
      }
      const created: AdminAccount = {
        account_id: `3f0c1b0e-0000-4000-8000-${String(state.accounts.length).padStart(12, '0')}`,
        sign_in_name: body.sign_in_name.toLowerCase(),
        display_name: body.display_name,
        is_active: true,
        is_administrator: false,
        must_change_password: true,
        temporary_password_expires_at: new Date(Date.now() + 14 * DAY).toISOString(),
        created_at: new Date().toISOString(),
        last_sign_in_at: null,
      };
      state.accounts.push(created);
      record('account_created', created);
      return route.fulfill({ status: 201, json: created });
    }
    const [, accountId, operation] = path.split('/');
    const target = state.accounts.find((a) => a.account_id === accountId);
    if (!target) {
      return route.fulfill(problem(404, 'Not found'));
    }
    if (operation === 'deactivate') {
      target.is_active = false;
      target.is_administrator = false;
      record('account_deactivated', target);
    } else if (operation === 'reactivate') {
      target.is_active = true;
      record('account_reactivated', target);
    } else if (operation === 'administrator') {
      target.is_administrator = method === 'PUT';
      record(method === 'PUT' ? 'administrator_granted' : 'administrator_revoked', target);
    } else if (operation === 'temporary-password') {
      target.must_change_password = true;
      target.temporary_password_expires_at = new Date(Date.now() + 14 * DAY).toISOString();
      record('temporary_password_set', target);
    }
    return route.fulfill({ json: target });
  });
  return state;
}

/**
 * A menu, a dialog or a message below a field fades in; half-transparent text would be
 * measured as low contrast. An animation exists only once the page was painted with what is
 * new, so a frame goes by first. A cancelled animation rejects `finished` (seen in WebKit)
 * and is over as well.
 */
async function violationsOnceSettled(page: Page) {
  await page.evaluate(async () => {
    await new Promise((painted) => requestAnimationFrame(() => requestAnimationFrame(painted)));
    await Promise.all(document.getAnimations().map((a) => a.finished.catch(() => undefined)));
  });
  return wcagViolations(page);
}

/** A menu leaves with an animation; the next one must not open beside it. */
async function menuGone(page: Page): Promise<void> {
  await expect(page.getByRole('menuitem')).toHaveCount(0);
}

function accountRow(page: Page, signInName: string) {
  return page.getByRole('row').filter({ hasText: signInName });
}

test.describe('Administration (spec 013, PR 1)', () => {
  test('REQ-AD-011: an administrator creates an account', async ({ page }) => {
    const backend = await stubBackend(page, CARLA, [CARLA, EMRE]);
    await page.goto('/');
    await page
      .getByRole('navigation', { name: 'Main' })
      .getByRole('link', { name: 'Administration' })
      .click();
    // REQ-AD-081: the screen opens its first part, which has its own address.
    await expect(page).toHaveURL('/administration/accounts');
    await expect(page).toHaveTitle('Accounts · Administration · FEBio Web Platform');
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Administration');
    await expect(page.getByRole('table', { name: 'Accounts' }).getByRole('row')).toHaveCount(3);

    await page.getByRole('button', { name: 'Create account' }).click();
    const dialog = page.getByRole('dialog', { name: 'Create account' });
    // The dialog takes the focus after its opening animation; do not type before that.
    await expect(dialog.getByLabel('Sign-in name')).toBeFocused();
    await dialog.getByLabel('Sign-in name').fill('dan@example.com');
    await dialog.getByLabel('Display name').fill('Dan Example');
    const password = dialog.getByLabel('Temporary password', { exact: true });
    // REQ-AD-084: the rules are stated, the input is hidden and can be shown.
    await expect(dialog).toContainText(
      'At least 12 and at most 128 characters, and not the same as the sign-in name.',
    );
    await expect(password).toHaveAttribute('type', 'password');

    // A password the server refuses is said at the field; the dialog stays.
    await password.fill('short');
    await dialog.getByRole('button', { name: 'Create', exact: true }).click();
    await expect(dialog).toContainText('The password must have at least 12 characters.');

    await password.fill(TEMPORARY_PASSWORD);
    await dialog.getByRole('button', { name: 'Show temporary password' }).click();
    await expect(password).toHaveAttribute('type', 'text');
    await dialog.getByRole('button', { name: 'Create', exact: true }).click();

    await expect(dialog).toHaveCount(0);
    await expect(page.getByRole('status')).toHaveText(
      /^Account created\. Tell Dan Example the temporary password; they must change it by \S.+\.$/,
    );
    const row = accountRow(page, 'dan@example.com');
    await expect(row).toContainText('Dan Example');
    await expect(row).toContainText('Active');
    await expect(row).toContainText('Yes, by');
    // After the account is created the password is not on the screen any more.
    await expect(page.locator('body')).not.toContainText(TEMPORARY_PASSWORD);
    expect(backend.calls.at(-1)).toEqual({
      method: 'POST',
      path: 'accounts',
      body: {
        sign_in_name: 'dan@example.com',
        display_name: 'Dan Example',
        temporary_password: TEMPORARY_PASSWORD,
      },
    });

    // REQ-AD-062: the record names the action; REQ-AD-081: each part has its address.
    await page
      .getByRole('navigation', { name: 'Administration' })
      .getByRole('link', { name: 'Record' })
      .click();
    await expect(page).toHaveURL('/administration/record');
    const entries = page.getByRole('table', { name: /Administrator actions/ }).getByRole('row');
    await expect(entries.nth(1)).toContainText('Carla Example');
    await expect(entries.nth(1)).toContainText('Created an account');
    await expect(entries.nth(1)).toContainText('Dan Example');
    await expect(entries.nth(1)).toContainText('Done');
    await expect(entries.nth(2)).toContainText('Server command');

    for (const part of ['ownership', 'groups']) {
      await page.goto(`/administration/${part}`);
      await expect(page.getByRole('heading', { level: 2 })).toHaveText(
        part === 'ownership' ? 'Ownership' : 'Groups',
      );
    }
    await page.goto('/administration');
    await expect(page).toHaveURL('/administration/accounts');
  });

  test('REQ-AD-083, REQ-AD-082: the row menu works with the keyboard and deactivating asks first', async ({
    page,
  }) => {
    const backend = await stubBackend(page, CARLA, [ANNA, CARLA, EMRE]);
    await page.goto('/administration/accounts');

    // The own account: the actions the server would refuse are there, disabled, with the reason.
    const own = accountRow(page, 'carla@example.com').getByRole('button', {
      name: 'Actions for Carla Example',
    });
    await own.focus();
    await page.keyboard.press('Enter');
    const deactivateOwn = page.getByRole('menuitem', { name: 'Deactivate' });
    await expect(deactivateOwn).toBeDisabled();
    await expect(deactivateOwn).toHaveAccessibleDescription('This is your own account.');
    await expect(page.getByRole('menuitem', { name: 'Set temporary password' })).toBeDisabled();
    await expect(page.getByRole('menuitem', { name: 'Remove administrator role' })).toBeEnabled();
    // It can be reached with the keyboard, so the reason is read out.
    await page.keyboard.press('ArrowDown');
    await expect(deactivateOwn).toBeFocused();
    await page.keyboard.press('Enter');
    await expect(page.getByRole('dialog')).toHaveCount(0);
    await page.keyboard.press('Escape');
    await menuGone(page);
    await expect(own).toBeFocused();

    const annas = accountRow(page, 'anna@example.com').getByRole('button', {
      name: 'Actions for Anna Example',
    });
    await annas.focus();
    await page.keyboard.press('Enter');
    await page.getByRole('menuitem', { name: 'Deactivate' }).press('Enter');
    const dialog = page.getByRole('dialog', { name: 'Deactivate account' });
    await expect(dialog).toContainText(
      'Deactivate Anna Example? Their sessions end and they can no longer sign in. ' +
        'Their administrator role is removed.',
    );
    // Giving up changes nothing and puts the focus back on the row's menu button.
    await dialog.getByRole('button', { name: 'Cancel' }).click();
    await menuGone(page);
    await expect(annas).toBeFocused();
    expect(backend.calls).toEqual([]);

    await page.keyboard.press('Enter');
    await page.getByRole('menuitem', { name: 'Deactivate' }).press('Enter');
    await dialog.getByRole('button', { name: 'Deactivate' }).click();
    await expect(accountRow(page, 'anna@example.com')).toContainText('Deactivated');
    await expect(page.getByRole('status')).toHaveText('Anna Example is deactivated.');
    await expect(annas).toBeFocused();
    await menuGone(page);
    expect(backend.calls.map((call) => [call.method, call.path])).toEqual([
      ['POST', `accounts/${ANNA.account_id}/deactivate`],
    ]);

    // Carla is the only active administrator now: the role cannot be given up.
    await own.click();
    const removeRole = page.getByRole('menuitem', { name: 'Remove administrator role' });
    await expect(removeRole).toBeDisabled();
    await expect(removeRole).toHaveAccessibleDescription(
      'The platform needs at least one active administrator.',
    );
  });

  test('REQ-AD-080: without the role there is no link and the address shows "Page not available"', async ({
    page,
  }) => {
    const dan = account('Dan');
    await stubBackend(page, dan, [CARLA, dan]);
    await page.goto('/');
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Setups');
    await expect(page.getByRole('link', { name: 'Administration' })).toHaveCount(0);

    for (const address of [
      '/administration',
      '/administration/accounts',
      '/administration/record',
    ]) {
      await page.goto(address);
      await expect(page).toHaveURL(address);
      await expect(page.getByRole('heading', { level: 1 })).toHaveText('Page not available');
      await expect(page).toHaveTitle('Page not available · FEBio Web Platform');
    }
  });

  test('REQ-AD-085: first sign-in with a temporary password leads through the password change', async ({
    page,
  }) => {
    const dan = account('Dan', {
      must_change_password: true,
      temporary_password_expires_at: new Date(Date.now() + 14 * DAY).toISOString(),
      last_sign_in_at: null,
    });
    await stubBackend(page, null, [CARLA, dan]);

    await page.goto('/materials');
    await expect(page).toHaveURL('/sign-in?returnUrl=%2Fmaterials');
    await page.getByLabel('Sign-in name').fill('dan@example.com');
    await page.getByLabel('Password', { exact: true }).fill(TEMPORARY_PASSWORD);
    await page.getByRole('button', { name: 'Sign in' }).click();

    // Only the change-password page, with the reason; the page asked for is remembered.
    await expect(page).toHaveURL('/account/password?returnUrl=%2Fmaterials');
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Change password');
    await expect(page.locator('[data-must-change]')).toHaveText(
      'Your password was set by an administrator. Choose your own password to continue.',
    );
    await expect(page.getByRole('navigation', { name: 'Main' })).toHaveCount(0);

    // Every other address leads back here, also after a reload.
    await page.goto('/setups');
    await expect(page).toHaveURL('/account/password?returnUrl=%2Fsetups');
    await page.goto('/account/password?returnUrl=%2Fmaterials');
    await expect(page.locator('[data-must-change]')).toBeVisible();

    // The sign-out control stays.
    await page.getByRole('button', { name: 'Dan Example' }).click();
    await expect(page.getByRole('menuitem', { name: 'Sign out' })).toBeVisible();
    await page.keyboard.press('Escape');

    // REQ-AD-022: the temporary password is not accepted as the new one.
    await page.getByLabel('Current password').fill(TEMPORARY_PASSWORD);
    await page.getByLabel('New password', { exact: true }).fill(TEMPORARY_PASSWORD);
    await page.getByLabel('Repeat new password').fill(TEMPORARY_PASSWORD);
    await page.getByRole('button', { name: 'Change password' }).click();
    await expect(
      page.getByText('The new password must differ from the temporary password.'),
    ).toBeVisible();
    await expect(page).toHaveURL('/account/password?returnUrl=%2Fmaterials');

    await page.getByLabel('New password', { exact: true }).fill(OWN_PASSWORD);
    await page.getByLabel('Repeat new password').fill(OWN_PASSWORD);
    await page.getByRole('button', { name: 'Change password' }).click();

    // The remembered page, and the app as every user has it.
    await expect(page).toHaveURL('/materials');
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Materials');
    await expect(page.getByRole('navigation', { name: 'Main' }).getByRole('link')).toHaveText([
      'Setups',
      'Materials',
    ]);
    await page.goto('/setups');
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Setups');
  });

  test('REQ-AD-085: a request refused with "password_change_required" leads to the change-password page', async ({
    page,
  }) => {
    // The mark is set while the user works: the next request tells the app.
    const dan = account('Dan');
    const backend = await stubBackend(page, dan, [CARLA, dan]);
    await page.goto('/setups');
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Setups');

    backend.accounts.find((a) => a.sign_in_name === dan.sign_in_name)!.must_change_password = true;
    await page
      .getByRole('navigation', { name: 'Main' })
      .getByRole('link', { name: 'Materials' })
      .click();
    await expect(page).toHaveURL('/account/password?returnUrl=%2Fmaterials');
    await expect(page.locator('[data-must-change]')).toBeVisible();
    await expect(page.getByRole('navigation', { name: 'Main' })).toHaveCount(0);
  });

  test('REQ-AD-088: a taken-back role is explained', async ({ page }) => {
    const dan = account('Dan');
    const backend = await stubBackend(page, CARLA, [ANNA, CARLA, dan]);
    await page.goto('/administration/accounts');
    await expect(accountRow(page, 'dan@example.com')).toBeVisible();

    // Anna takes Carla's role back while Carla has the screen open.
    backend.accounts.find((a) => a.sign_in_name === CARLA.sign_in_name)!.is_administrator = false;
    await accountRow(page, 'dan@example.com')
      .getByRole('button', { name: 'Actions for Dan Example' })
      .click();
    await page.getByRole('menuitem', { name: 'Make administrator' }).click();

    await expect(page.getByRole('alert').filter({ hasText: 'administrator role' })).toHaveText(
      /Your administrator role was taken back\./,
    );
    await expect(page).toHaveURL('/setups'); // the start page
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Setups');
    await expect(page.getByRole('link', { name: 'Administration' })).toHaveCount(0);
    expect(
      backend.accounts.find((a) => a.sign_in_name === dan.sign_in_name)!.is_administrator,
    ).toBe(false);

    await page.getByRole('button', { name: 'Dismiss' }).click();
    await expect(page.getByText('Your administrator role was taken back.')).toHaveCount(0);
    await page.goto('/administration/accounts');
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Page not available');
  });

  for (const theme of ['light', 'dark'] as const) {
    test(
      `REQ-AD-089: Accounts has no axe violations in both themes (${theme})`,
      { tag: '@cross-browser' },
      async ({ page }) => {
        const dan = account('Dan', {
          must_change_password: true,
          temporary_password_expires_at: new Date(Date.now() + 14 * DAY).toISOString(),
          last_sign_in_at: null,
        });
        await stubBackend(page, CARLA, [CARLA, dan, EMRE]);
        await presetPreference(page, theme);
        await page.goto('/administration/accounts');
        await expect(page.getByRole('table', { name: 'Accounts' }).getByRole('row')).toHaveCount(4);
        expect(await shownTheme(page)).toBe(theme);
        expect(await violationsOnceSettled(page)).toEqual([]);

        // The menu of the own row, with the actions that are disabled and their reasons.
        await page.getByRole('button', { name: 'Actions for Carla Example' }).click();
        await expect(page.getByRole('menuitem', { name: 'Deactivate' })).toBeDisabled();
        expect(await violationsOnceSettled(page)).toEqual([]);
        await page.keyboard.press('Escape');
        await menuGone(page);

        // The confirmation.
        await page.getByRole('button', { name: 'Actions for Dan Example' }).click();
        await page.getByRole('menuitem', { name: 'Deactivate' }).click();
        await expect(page.getByRole('dialog')).toContainText('Deactivate Dan Example?');
        expect(await violationsOnceSettled(page)).toEqual([]);
        await page.getByRole('button', { name: 'Cancel' }).click();

        // A table wider than the window scrolls in its own frame, not the page (REQ-DL-022).
        await expect(page.getByRole('button', { name: 'Actions for Dan Example' })).toBeFocused();
        expect(
          await page.evaluate(() => {
            const root = document.documentElement;
            return root.scrollWidth - root.clientWidth;
          }),
        ).toBe(0);

        // The dialog with a refusal at the field and the note of what was done.
        await page.getByRole('button', { name: 'Create account' }).click();
        const dialog = page.getByRole('dialog', { name: 'Create account' });
        // The dialog takes the focus after its opening animation; do not type before that.
        await expect(dialog.getByLabel('Sign-in name')).toBeFocused();
        await dialog.getByLabel('Sign-in name').fill('anna@example.com');
        await dialog.getByLabel('Temporary password', { exact: true }).fill('short');
        await dialog.getByRole('button', { name: 'Create', exact: true }).click();
        await expect(dialog).toContainText('Enter a display name.');
        expect(await violationsOnceSettled(page)).toEqual([]);
        await dialog.getByLabel('Display name').fill('Anna Example');
        await dialog.getByLabel('Temporary password', { exact: true }).fill(TEMPORARY_PASSWORD);
        await dialog.getByRole('button', { name: 'Create', exact: true }).click();
        await expect(page.getByRole('status')).toContainText('Account created.');
        expect(await violationsOnceSettled(page)).toEqual([]);
      },
    );

    test(
      `REQ-AD-089: Record, the parts to come and the notes have no axe violations (${theme})`,
      { tag: '@cross-browser' },
      async ({ page }) => {
        const backend = await stubBackend(page, CARLA, [ANNA, CARLA]);
        backend.record.unshift({
          ...backend.record[0],
          entry_id: 2,
          actor_kind: 'administrator',
          actor_name: 'Anna Example',
          action: 'administrator_revoked',
          outcome: 'refused',
          reason: 'last_administrator',
        });
        await presetPreference(page, theme);
        await page.goto('/administration/record');
        await expect(page.getByRole('table').getByRole('row')).toHaveCount(3);
        await expect(page.getByRole('table')).toContainText(
          'Refused: the platform needs at least one active administrator',
        );
        expect(await shownTheme(page)).toBe(theme);
        expect(await violationsOnceSettled(page)).toEqual([]);

        await page.goto('/administration/ownership');
        await expect(page.getByRole('heading', { level: 2 })).toHaveText('Ownership');
        expect(await violationsOnceSettled(page)).toEqual([]);

        // The role is taken back: the note on the start page, then "Page not available".
        backend.accounts.find((a) => a.sign_in_name === CARLA.sign_in_name)!.is_administrator =
          false;
        await page
          .getByRole('navigation', { name: 'Administration' })
          .getByRole('link', { name: 'Record' })
          .click();
        await expect(page.getByText('Your administrator role was taken back.')).toBeVisible();
        await expect(page.getByRole('heading', { level: 1 })).toHaveText('Setups');
        expect(await violationsOnceSettled(page)).toEqual([]);
        await page.goto('/administration/record');
        await expect(page.getByRole('heading', { level: 1 })).toHaveText('Page not available');
        expect(await violationsOnceSettled(page)).toEqual([]);

        // The change-password page of an account that must change its password.
        backend.accounts.find((a) => a.sign_in_name === CARLA.sign_in_name)!.must_change_password =
          true;
        await page.goto('/setups');
        await expect(page.locator('[data-must-change]')).toBeVisible();
        expect(await violationsOnceSettled(page)).toEqual([]);
      },
    );
  }
});
