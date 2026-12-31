import { Page, Route, expect, test } from '@playwright/test';
import {
  SESSION_URL,
  StubAccount,
  chooseOption,
  optionTexts,
  presetPreference,
  problem,
  sessionBody,
  shownTheme,
  wcagViolations,
} from './helpers';
import { SETUP_ID, SetupApiStub, stubSetupApi } from './setup-api-stub';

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

/** The body of `adminPreviewTransfer` and `adminTransferOwnership`. */
interface TransferSelection {
  source:
    | { kind: 'item'; item_kind: 'setup' | 'material'; item_id: string }
    | { kind: 'account'; account_id: string }
    | { kind: 'no_owner' };
  only: 'setups' | 'materials' | null;
  to_account_id: string;
}

/** Items besides the setups of `stubSetupApi`; `owner` is a display name, null for no owner. */
interface OwnedItems {
  owner: string | null;
  setups: number;
  materials: number;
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
  /** The setups behind the start page; their owners are read and changed by the transfers. */
  setups: SetupApiStub;
  /** What the accounts own besides those setups (PR 2). */
  items: OwnedItems[];
}

/**
 * A backend stand-in for the operations of spec 013, PR 1 and PR 2: the session with the two
 * facts of REQ-AD-008, the password change, the accounts, the record, and the overview and
 * the transfers of ownership. Like the server, it decides
 * from its own state: `/admin` answers 403 "Not allowed" to an account without the role, and
 * every protected operation answers 403 `password_change_required` to an account that must
 * change its password (REQ-AD-007, REQ-AD-021).
 */
async function stubBackend(
  page: Page,
  signedIn: AdminAccount | null,
  accounts: AdminAccount[],
): Promise<Backend> {
  // The pages behind the start page and "Materials"; registered first, so the routes below win.
  const setups = await stubSetupApi(page, {}, signedIn?.display_name);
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
    setups,
    items: [],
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

  /** The setups and materials of one owner (a display name), or of no owner (null). */
  const owned = (owner: string | null) => {
    const stubbed = [...setups.setups.values()].filter((s) => s.exists && s.owner === owner);
    const others = state.items.filter((item) => item.owner === owner);
    return {
      setups: stubbed.length + others.reduce((sum, item) => sum + item.setups, 0),
      materials: others.reduce((sum, item) => sum + item.materials, 0),
    };
  };
  const overview = () => ({
    deactivated_owners: state.accounts
      .filter((a) => !a.is_active)
      .map((a) => ({
        account_id: a.account_id,
        display_name: a.display_name,
        ...owned(a.display_name),
      }))
      .filter((owner) => owner.setups + owner.materials > 0),
    without_owner: owned(null),
  });
  /** A preview or a transfer, decided as the server does (contracts/rest-api.md). */
  const transfer = (selection: TransferSelection, preview: boolean) => {
    const { source, only } = selection;
    const to = state.accounts.find((a) => a.account_id === selection.to_account_id);
    if (!to) {
      return problem(404, 'Account not found', 'The new owner does not exist.');
    }
    if (to === current()) {
      return problem(409, 'Own account', 'You cannot transfer items to your own account.');
    }
    if (!to.is_active) {
      return problem(409, 'Account deactivated', `${to.display_name} is deactivated.`);
    }
    const ownerActive = problem(409, 'Owner is active', 'The owner of these items is active.');
    const newOwner = { owner: to.display_name, ownerActive: true, mine: false };
    let counts: { setups: number; materials: number };
    let target: Pick<RecordEntry, 'target_kind' | 'target_name'>;
    if (source.kind === 'item') {
      const setup = setups.setups.get(source.item_id);
      if (source.item_kind !== 'setup' || !setup?.exists) {
        return problem(404, 'Item not found', 'The item does not exist.');
      }
      if (setup.owner !== null && setup.ownerActive) {
        return ownerActive;
      }
      counts = { setups: 1, materials: 0 };
      target = { target_kind: 'setup', target_name: setup.name };
      if (!preview) {
        Object.assign(setup, newOwner);
      }
    } else {
      const from =
        source.kind === 'account'
          ? state.accounts.find((a) => a.account_id === source.account_id)
          : null;
      if (from === undefined) {
        return problem(404, 'Account not found', 'The account does not exist.');
      }
      if (from?.is_active) {
        return ownerActive;
      }
      const owner = from?.display_name ?? null;
      const all = owned(owner);
      counts = {
        setups: only === 'materials' ? 0 : all.setups,
        materials: only === 'setups' ? 0 : all.materials,
      };
      target = { target_kind: 'items', target_name: owner };
      if (!preview) {
        if (only !== 'materials') {
          [...setups.setups.values()]
            .filter((s) => s.exists && s.owner === owner)
            .forEach((s) => Object.assign(s, newOwner));
        }
        for (const item of state.items.filter((i) => i.owner === owner)) {
          const moved: OwnedItems = { owner: to.display_name, setups: 0, materials: 0 };
          if (only !== 'materials') {
            moved.setups = item.setups;
            item.setups = 0;
          }
          if (only !== 'setups') {
            moved.materials = item.materials;
            item.materials = 0;
          }
          state.items.push(moved);
        }
      }
    }
    if (!preview) {
      state.record.unshift({
        entry_id: state.record.length + 1,
        created_at: new Date().toISOString(),
        actor_kind: 'administrator',
        actor_name: current()!.display_name,
        action: 'ownership_transferred',
        ...target,
        details: {
          source: source.kind,
          from_name: target.target_kind === 'items' ? target.target_name : null,
          to_name: to.display_name,
          ...counts,
        },
        outcome: 'done',
        reason: null,
      });
    }
    return { json: counts };
  };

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
    if (path === 'ownership') {
      return route.fulfill({ json: overview() });
    }
    if (path.startsWith('ownership/transfers')) {
      return route.fulfill(
        transfer(request.postDataJSON() as TransferSelection, path.endsWith('/preview')),
      );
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

    for (const [part, heading] of [
      ['ownership', 'Items without an active owner'],
      ['groups', 'Groups'],
    ]) {
      await page.goto(`/administration/${part}`);
      await expect(page.getByRole('heading', { level: 2 })).toHaveText(heading);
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
      `REQ-AD-089: Record, the part to come and the notes have no axe violations (${theme})`,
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

        await page.goto('/administration/groups');
        await expect(page.getByRole('heading', { level: 2 })).toHaveText('Groups');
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

test.describe('Administration (spec 013, PR 2)', () => {
  /** A setup of Emre, whose account is deactivated; Carla, the administrator, may not change it. */
  function emresSetup(backend: Backend): void {
    Object.assign(backend.setups.state, {
      exists: true,
      name: 'O-ring seal',
      owner: EMRE.display_name,
      ownerActive: false,
      mine: false,
    });
  }

  function ownerRow(page: Page, owner: string) {
    return page
      .getByRole('table', { name: 'Items without an active owner' })
      .getByRole('row')
      .filter({ hasText: owner });
  }

  test('REQ-AD-086: an administrator transfers a single setup from its menu', async ({ page }) => {
    const backend = await stubBackend(page, CARLA, [ANNA, CARLA, EMRE]);
    emresSetup(backend);
    await page.goto('/setups');
    // The setup of a colleague is listed with "Show everyone's".
    await page.getByRole('switch', { name: "Show everyone's" }).click();
    const row = page.getByRole('row').filter({ hasText: 'O-ring seal' });
    await expect(row).toContainText('Emre Example');

    // With the keyboard: the menu of the row, then its entry.
    const more = row.getByRole('button', { name: 'More actions for O-ring seal' });
    await more.focus();
    await page.keyboard.press('Enter');
    await page.getByRole('menuitem', { name: 'Transfer ownership…' }).press('Enter');
    const dialog = page.getByRole('dialog', { name: 'Transfer ownership' });
    await expect(dialog).toContainText('Setup "O-ring seal"');
    // One item: nothing to choose between setups and materials.
    await expect(dialog.getByRole('radio')).toHaveCount(0);

    // REQ-AD-035: active accounts by display name and sign-in name, without Carla's own.
    const owner = dialog.getByRole('combobox', { name: 'New owner' });
    expect(await optionTexts(owner)).toEqual(['Anna Example (anna@example.com)']);
    await chooseOption(owner, 'Anna Example (anna@example.com)');
    await dialog.getByRole('button', { name: 'Continue' }).click();

    // REQ-AD-083: the numbers are stated before anything is transferred.
    await expect(dialog.getByRole('status')).toHaveText(
      '1 setup and 0 materials will get the owner Anna Example.',
    );
    const selection = {
      source: { kind: 'item', item_kind: 'setup', item_id: SETUP_ID },
      only: null,
      to_account_id: ANNA.account_id,
    };
    expect(backend.calls).toEqual([
      { method: 'POST', path: 'ownership/transfers/preview', body: selection },
    ]);
    expect(backend.setups.state.owner).toBe(EMRE.display_name);

    await dialog.getByRole('button', { name: 'Transfer', exact: true }).click();
    await expect(dialog.getByRole('status')).toHaveText('Transferred 1 setup and 0 materials.');
    expect(backend.calls.at(-1)).toEqual({
      method: 'POST',
      path: 'ownership/transfers',
      body: selection,
    });
    await dialog.getByRole('button', { name: 'Close' }).click();
    await expect(dialog).toHaveCount(0);

    // The list was read again: the new owner, and no transfer for an active owner (REQ-AD-036).
    await expect(row).toContainText('Anna Example');
    await expect(more).toHaveCount(0);
    await expect(page.getByRole('heading', { level: 1 })).toBeFocused();

    // REQ-AD-062: the record says what went to whom.
    await page.goto('/administration/record');
    const entry = page.getByRole('row').nth(1);
    await expect(entry).toContainText('Transferred ownership');
    await expect(entry).toContainText('O-ring seal → Anna Example');
  });

  test('REQ-AD-086: the setup screen offers the transfer of its setup', async ({ page }) => {
    const backend = await stubBackend(page, CARLA, [ANNA, CARLA, EMRE]);
    emresSetup(backend);
    await page.goto(`/setups/${SETUP_ID}`);
    await expect(page.locator('[data-read-only]')).toContainText(
      'This setup belongs to Emre Example.',
    );
    await page.getByRole('button', { name: 'More actions' }).click();
    await page.getByRole('menuitem', { name: 'Transfer ownership…' }).click();
    const dialog = page.getByRole('dialog', { name: 'Transfer ownership' });

    // Giving up changes nothing and puts the focus back on the menu button.
    await dialog.getByRole('button', { name: 'Cancel' }).click();
    await menuGone(page);
    await expect(page.getByRole('button', { name: 'More actions' })).toBeFocused();
    expect(backend.calls).toEqual([]);

    await page.keyboard.press('Enter');
    await page.getByRole('menuitem', { name: 'Transfer ownership…' }).press('Enter');
    await chooseOption(
      dialog.getByRole('combobox', { name: 'New owner' }),
      'Anna Example (anna@example.com)',
    );
    await dialog.getByRole('button', { name: 'Continue' }).click();
    await dialog.getByRole('button', { name: 'Transfer', exact: true }).click();
    await expect(dialog.getByRole('status')).toHaveText('Transferred 1 setup and 0 materials.');
    await dialog.getByRole('button', { name: 'Close' }).click();

    await expect(page.locator('[data-read-only]')).toContainText(
      'This setup belongs to Anna Example.',
    );
    await expect(page.getByRole('button', { name: 'More actions' })).toHaveCount(0);
    await expect(page.getByRole('heading', { level: 1 })).toBeFocused();
  });

  test('REQ-AD-086: "Ownership" lists the items without an active owner and transfers them', async ({
    page,
  }) => {
    const dan = account('Dan');
    const backend = await stubBackend(page, CARLA, [ANNA, CARLA, dan, EMRE]);
    emresSetup(backend);
    backend.items = [
      { owner: EMRE.display_name, setups: 3, materials: 2 },
      { owner: null, setups: 0, materials: 1 },
      { owner: ANNA.display_name, setups: 5, materials: 5 },
    ];
    await page.goto('/administration/ownership');
    await expect(page).toHaveTitle('Ownership · Administration · FEBio Web Platform');
    await expect(page.getByRole('heading', { level: 2 })).toHaveText(
      'Items without an active owner',
    );
    // Anna is active: her items are not listed (REQ-AD-033).
    const table = page.getByRole('table', { name: 'Items without an active owner' });
    await expect(table.getByRole('row')).toHaveCount(3);
    await expect(ownerRow(page, 'Emre Example').getByRole('cell')).toHaveText([
      '4',
      '2',
      'Transfer…',
    ]);
    await expect(ownerRow(page, 'Emre Example')).toContainText('deactivated');
    await expect(ownerRow(page, 'No owner').getByRole('cell')).toHaveText(['0', '1', 'Transfer…']);

    // With the keyboard; the button says whose items it is about.
    const transfer = ownerRow(page, 'Emre Example').getByRole('button', { name: 'Transfer…' });
    await expect(transfer).toHaveAccessibleDescription('Emre Example deactivated');
    await transfer.focus();
    await page.keyboard.press('Enter');
    const dialog = page.getByRole('dialog', { name: 'Transfer ownership' });
    await expect(dialog).toContainText('Items of Emre Example');
    await expect(dialog.getByRole('radio', { name: 'All items' })).toBeChecked();

    // Without a new owner nothing is asked from the server.
    await dialog.getByRole('button', { name: 'Continue' }).click();
    await expect(dialog.getByRole('alert')).toHaveText('Choose the new owner.');
    expect(backend.calls).toEqual([]);

    const owner = dialog.getByRole('combobox', { name: 'New owner' });
    expect(await optionTexts(owner)).toEqual([
      'Anna Example (anna@example.com)',
      'Dan Example (dan@example.com)',
    ]);
    await dialog.getByRole('radio', { name: 'Only setups' }).check();
    await chooseOption(owner, 'Dan Example (dan@example.com)');
    await dialog.getByRole('button', { name: 'Continue' }).click();
    await expect(dialog.getByRole('status')).toHaveText(
      '4 setups and 0 materials will get the owner Dan Example.',
    );

    // "Back" keeps the choice; all items this time.
    await dialog.getByRole('button', { name: 'Back' }).click();
    await expect(owner).toHaveText('Dan Example (dan@example.com)');
    await dialog.getByRole('radio', { name: 'All items' }).check();
    await dialog.getByRole('button', { name: 'Continue' }).click();
    await expect(dialog.getByRole('status')).toHaveText(
      '4 setups and 2 materials will get the owner Dan Example.',
    );
    // Dan is deactivated in the meantime: the transfer is refused with the reason (REQ-AD-032).
    backend.accounts.find((a) => a.sign_in_name === dan.sign_in_name)!.is_active = false;
    await dialog.getByRole('button', { name: 'Transfer', exact: true }).click();
    await expect(dialog.getByRole('alert')).toHaveText('Dan Example is deactivated.');
    expect(await optionTexts(owner)).toEqual(['Anna Example (anna@example.com)']);

    await chooseOption(owner, 'Anna Example (anna@example.com)');
    await dialog.getByRole('button', { name: 'Continue' }).click();
    await dialog.getByRole('button', { name: 'Transfer', exact: true }).click();
    await expect(dialog.getByRole('status')).toHaveText('Transferred 4 setups and 2 materials.');
    expect(backend.calls.at(-1)).toEqual({
      method: 'POST',
      path: 'ownership/transfers',
      body: {
        source: { kind: 'account', account_id: EMRE.account_id },
        only: null,
        to_account_id: ANNA.account_id,
      },
    });
    // Escape closes as "Close" does; the row is gone, so the heading gets the focus.
    await page.keyboard.press('Escape');
    await expect(dialog).toHaveCount(0);
    await expect(table.getByRole('row')).toHaveCount(2);
    await expect(ownerRow(page, 'Emre Example')).toHaveCount(0);
    await expect(page.getByRole('heading', { level: 2 })).toBeFocused();
    expect(backend.setups.state.owner).toBe(ANNA.display_name);

    // The rest: the items without an owner. Afterwards nothing is left.
    await ownerRow(page, 'No owner').getByRole('button', { name: 'Transfer…' }).click();
    await expect(dialog).toContainText('Items without an owner');
    await chooseOption(owner, 'Anna Example (anna@example.com)');
    await dialog.getByRole('button', { name: 'Continue' }).click();
    await dialog.getByRole('button', { name: 'Transfer', exact: true }).click();
    await expect(dialog.getByRole('status')).toHaveText('Transferred 0 setups and 1 material.');
    await dialog.getByRole('button', { name: 'Close' }).click();
    await expect(page.getByText('Every item has an active owner.')).toBeVisible();
    await expect(table).toHaveCount(0);

    await page
      .getByRole('navigation', { name: 'Administration' })
      .getByRole('link', { name: 'Record' })
      .click();
    const entries = page.getByRole('table', { name: /Administrator actions/ }).getByRole('row');
    await expect(entries.nth(1)).toContainText('Items without an owner → Anna Example');
    await expect(entries.nth(2)).toContainText('Items of Emre Example → Anna Example');
  });

  test('REQ-AD-086: without the role no item offers the transfer', async ({ page }) => {
    const dan = account('Dan');
    const backend = await stubBackend(page, dan, [CARLA, dan, EMRE]);
    emresSetup(backend);
    await page.goto('/setups');
    await page.getByRole('switch', { name: "Show everyone's" }).click();
    await expect(page.getByRole('row').filter({ hasText: 'O-ring seal' })).toContainText(
      'Emre Example',
    );
    await expect(page.getByRole('button', { name: /More actions/ })).toHaveCount(0);
    await page.goto(`/setups/${SETUP_ID}`);
    await expect(page.locator('[data-read-only]')).toBeVisible();
    await expect(page.getByRole('button', { name: /More actions/ })).toHaveCount(0);
  });

  for (const theme of ['light', 'dark'] as const) {
    test(
      `REQ-AD-089: Ownership has no axe violations in both themes (${theme})`,
      { tag: '@cross-browser' },
      async ({ page }) => {
        const backend = await stubBackend(page, CARLA, [ANNA, CARLA, EMRE]);
        emresSetup(backend);
        backend.items = [
          { owner: EMRE.display_name, setups: 3, materials: 2 },
          { owner: null, setups: 0, materials: 1 },
        ];
        await presetPreference(page, theme);
        await page.goto('/administration/ownership');
        const table = page.getByRole('table', { name: 'Items without an active owner' });
        await expect(table.getByRole('row')).toHaveCount(3);
        expect(await shownTheme(page)).toBe(theme);
        expect(await violationsOnceSettled(page)).toEqual([]);

        // The dialog: the choice with what is missing, the open list of accounts.
        await ownerRow(page, 'Emre Example').getByRole('button', { name: 'Transfer…' }).click();
        const dialog = page.getByRole('dialog', { name: 'Transfer ownership' });
        await expect(dialog.getByRole('radio')).toHaveCount(3);
        await dialog.getByRole('button', { name: 'Continue' }).click();
        await expect(dialog.getByRole('alert')).toHaveText('Choose the new owner.');
        expect(await violationsOnceSettled(page)).toEqual([]);
        const owner = dialog.getByRole('combobox', { name: 'New owner' });
        await owner.click();
        await expect(page.getByRole('option')).toHaveCount(1);
        expect(await violationsOnceSettled(page)).toEqual([]);
        await page.getByRole('option', { name: 'Anna Example (anna@example.com)' }).click();

        // The numbers before the transfer, and what was transferred.
        await dialog.getByRole('button', { name: 'Continue' }).click();
        await expect(dialog.getByRole('status')).toContainText('will get the owner Anna Example.');
        expect(await violationsOnceSettled(page)).toEqual([]);
        await dialog.getByRole('button', { name: 'Transfer', exact: true }).click();
        await expect(dialog.getByRole('status')).toContainText('Transferred 4 setups');
        expect(await violationsOnceSettled(page)).toEqual([]);
        await dialog.getByRole('button', { name: 'Close' }).click();
        await expect(table.getByRole('row')).toHaveCount(2);
        await expect(page.getByRole('heading', { level: 2 })).toBeFocused();
        expect(await violationsOnceSettled(page)).toEqual([]);

        // Nothing left to transfer.
        backend.items = [];
        await page.reload();
        await expect(page.getByText('Every item has an active owner.')).toBeVisible();
        expect(await violationsOnceSettled(page)).toEqual([]);

        // The entry in the menu of a setup whose owner is deactivated.
        Object.assign(backend.setups.state, { owner: EMRE.display_name, ownerActive: false });
        await page.goto('/setups');
        await page.getByRole('switch', { name: "Show everyone's" }).click();
        await page.getByRole('button', { name: 'More actions for O-ring seal' }).click();
        await expect(page.getByRole('menuitem', { name: 'Transfer ownership…' })).toBeVisible();
        expect(await violationsOnceSettled(page)).toEqual([]);
      },
    );
  }
});
