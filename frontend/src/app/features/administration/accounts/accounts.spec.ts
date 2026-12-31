import { ComponentFixture, TestBed } from '@angular/core/testing';
import { formatDate } from '@angular/common';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { signal } from '@angular/core';
import { MATERIAL_ANIMATIONS } from '@angular/material/core';
import type { ApiSchemas } from '../../../core/api/api-client';
import { AuthService } from '../../../core/auth/auth.service';
import { ANNA, CARLA, DAN, EMRE, NOT_ALLOWED_PROBLEM } from '../testing/administration-fixtures';
import { Accounts } from './accounts';

type Account = ApiSchemas['AdminAccountView'];

const URL = '/api/v1/admin/accounts';
const OWN_ACCOUNT = 'This is your own account.';
const LAST_ADMINISTRATOR =
  'The platform needs at least one active administrator whose password is not temporary.';
const DEACTIVATED = 'A deactivated account cannot be an administrator. Reactivate it first.';
const PASSWORD = 'a-temporary-password-1';

/** A time as the screen shows it, with every kind of space as one plain space. */
function when(value: string, format = 'medium'): string {
  return formatDate(value, format, 'en-US').replace(/\s+/g, ' ');
}

/** The table shows days, and the last sign-in to the minute; the notes show the full time. */
const DAY = 'mediumDate';
const MINUTE = 'MMM d, y, h:mm a';

describe('Accounts (Administration)', () => {
  let fixture: ComponentFixture<Accounts>;
  let http: HttpTestingController;
  let el: HTMLElement;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        { provide: MATERIAL_ANIMATIONS, useValue: { animationsDisabled: true } },
        {
          provide: AuthService,
          useValue: {
            account: signal({
              sign_in_name: CARLA.sign_in_name,
              display_name: CARLA.display_name,
            }),
          },
        },
      ],
    });
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
    // A dialog or menu a test left open must not reach the next test.
    document.querySelector('.cdk-overlay-container')?.replaceChildren();
  });

  async function open(rows: Account[]) {
    fixture = TestBed.createComponent(Accounts);
    el = fixture.nativeElement as HTMLElement;
    http.expectOne(URL).flush(rows);
    await settle();
  }

  async function settle() {
    await new Promise((resolve) => setTimeout(resolve));
    await fixture.whenStable();
    fixture.detectChanges();
  }

  function overlay(): HTMLElement {
    return document.querySelector('.cdk-overlay-container') as HTMLElement;
  }

  /** Text with runs of whitespace as one space. */
  function text(node: Element | null | undefined): string {
    return (node?.textContent ?? '').replace(/\s+/g, ' ').trim();
  }

  function row(account: Account): HTMLElement {
    const found = [...el.querySelectorAll<HTMLElement>('tbody tr')].find(
      (tr) => text(tr.children[1]) === account.sign_in_name,
    );
    if (!found) {
      throw new Error(`no row for ${account.sign_in_name}`);
    }
    return found;
  }

  function cells(account: Account): string[] {
    return [...row(account).children].slice(0, 7).map(text);
  }

  /** The label of a button or menu item without its icon and its reason. */
  function label(node: Element): string {
    const copy = node.cloneNode(true) as HTMLElement;
    copy.querySelectorAll('mat-icon, [aria-hidden="true"]').forEach((part) => part.remove());
    return text(copy);
  }

  function button(root: ParentNode, name: string): HTMLButtonElement {
    const found = [...root.querySelectorAll('button')].find(
      (candidate) => label(candidate) === name || candidate.getAttribute('aria-label') === name,
    );
    if (!found) {
      throw new Error(`no button "${name}"`);
    }
    return found;
  }

  async function click(root: ParentNode, name: string) {
    button(root, name).click();
    await settle();
  }

  /** Opens the menu of a row and returns its items. */
  async function menu(account: Account): Promise<HTMLElement[]> {
    await click(row(account), `Actions for ${account.display_name}`);
    return [...overlay().querySelectorAll<HTMLElement>('[role="menuitem"]')];
  }

  async function closeMenu() {
    overlay().querySelector<HTMLElement>('.cdk-overlay-backdrop')?.click();
    await settle();
  }

  async function choose(account: Account, action: string) {
    const item = (await menu(account)).find((candidate) => label(candidate) === action);
    if (!item) {
      throw new Error(`no action "${action}" for ${account.display_name}`);
    }
    item.click();
    await settle();
  }

  function disabled(item: HTMLElement): boolean {
    return item.getAttribute('aria-disabled') === 'true';
  }

  /** The reason an action is not offered: its accessible description. */
  function reason(item: HTMLElement): string | null {
    const id = item.getAttribute('aria-describedby');
    return id ? text(document.getElementById(id)) : null;
  }

  function dialog(): HTMLElement | null {
    return overlay().querySelector<HTMLElement>('mat-dialog-container');
  }

  function field(name: string): HTMLInputElement {
    return dialog()!.querySelector<HTMLInputElement>(`input[name="${name}"]`)!;
  }

  function type(name: string, value: string) {
    const input = field(name);
    input.value = value;
    input.dispatchEvent(new Event('input'));
  }

  function alertText(root: ParentNode = el): string {
    return text(root.querySelector('[role="alert"]'));
  }

  function statusText(): string {
    return text(el.querySelector('[role="status"]'));
  }

  function accountPath(account: Account, operation: string): string {
    return `${URL}/${account.account_id}/${operation}`;
  }

  it('REQ-AD-082: the table lists accounts with their states and actions', async () => {
    await open([ANNA, CARLA, DAN, EMRE]);

    expect(text(el.querySelector('table caption'))).toBe('Accounts');
    const head = [...el.querySelectorAll('thead th')];
    expect(head.map(text)).toEqual([
      'Display name',
      'Sign-in name',
      'State',
      'Administrator',
      'Must change password',
      'Created',
      'Last sign-in',
      'Actions',
    ]);
    expect(head.every((th) => th.getAttribute('scope') === 'col')).toBe(true);
    expect(row(DAN).querySelector('th')?.getAttribute('scope')).toBe('row');

    expect(cells(DAN)).toEqual([
      'Dan Example',
      'dan@example.com',
      'Active',
      'No',
      `Yes, by ${when(DAN.temporary_password_expires_at!, DAY)}`,
      when(DAN.created_at, DAY),
      'Never',
    ]);
    expect(cells(EMRE).slice(2, 5)).toEqual(['Deactivated', 'No', 'No']);
    expect(cells(ANNA).slice(2, 4)).toEqual(['Active', 'Yes']);
    expect(cells(ANNA)[6]).toBe(when(ANNA.last_sign_in_at!, MINUTE));
    // The own account is marked.
    expect(text(row(CARLA).querySelector('th .label'))).toBe('you');
    expect(row(ANNA).querySelector('th .label')).toBeNull();

    expect((await menu(DAN)).map(label)).toEqual([
      'Set temporary password',
      'Deactivate',
      'Make administrator',
    ]);
    await closeMenu();
    expect((await menu(EMRE)).map(label)).toEqual([
      'Set temporary password',
      'Reactivate',
      'Make administrator',
    ]);
    await closeMenu();
    const annas = await menu(ANNA);
    expect(annas.map(label)).toEqual([
      'Set temporary password',
      'Deactivate',
      'Remove administrator role',
    ]);
    expect(annas.map(disabled)).toEqual([false, false, false]);
    expect(button(el, 'Create account')).toBeTruthy();
  });

  it('REQ-AD-082: actions on the own account are disabled with the reason', async () => {
    await open([CARLA, DAN]);
    const items = await menu(CARLA);
    expect(items.map((item) => [label(item), disabled(item), reason(item)])).toEqual([
      ['Set temporary password', true, OWN_ACCOUNT],
      ['Deactivate', true, OWN_ACCOUNT],
      ['Remove administrator role', true, LAST_ADMINISTRATOR],
    ]);
    // The reason is also on the screen, next to the action.
    expect(text(items[1].querySelector('.reason'))).toBe(OWN_ACCOUNT);

    // A disabled action does nothing: no question and no request (afterEach verifies).
    for (const item of items) {
      item.click();
      await settle();
      expect(dialog()).toBeNull();
    }
  });

  it('REQ-AD-004: an administrator with a temporary password does not count as the last one', async () => {
    const dan = { ...DAN, is_administrator: true };
    await open([CARLA, dan]);
    const own = await menu(CARLA);
    expect([label(own[2]), disabled(own[2]), reason(own[2])]).toEqual([
      'Remove administrator role',
      true,
      LAST_ADMINISTRATOR,
    ]);
    await closeMenu();
    // Carla remains, so Dan's role can be taken back.
    expect((await menu(dan)).map(disabled)).toEqual([false, false, false]);
  });

  it('REQ-AD-004: with only temporary passwords nobody can lose the role, as on the server', async () => {
    const dan = { ...DAN, is_administrator: true };
    await open([{ ...CARLA, must_change_password: true }, dan]);
    const actions = await menu(dan);
    expect(actions.map(disabled)).toEqual([false, true, true]);
    expect(reason(actions[2])).toBe(LAST_ADMINISTRATOR);
  });

  it('REQ-AD-082, REQ-AD-003: a deactivated account cannot be made an administrator', async () => {
    await open([CARLA, DAN, EMRE]);
    const items = await menu(EMRE);
    const grant = items[2];
    expect([label(grant), disabled(grant), reason(grant)]).toEqual([
      'Make administrator',
      true,
      DEACTIVATED,
    ]);
    // No request and so no refused entry in the record (afterEach verifies).
    grant.click();
    await settle();
    expect(dialog()).toBeNull();
    await closeMenu();
    expect((await menu(DAN)).map(disabled)).toEqual([false, false, false]);
  });

  it('REQ-AD-082: with a second administrator the own role may be given up, the own account still not deactivated', async () => {
    await open([ANNA, CARLA]);
    const items = await menu(CARLA);
    expect(items.map((item) => [label(item), reason(item)])).toEqual([
      ['Set temporary password', OWN_ACCOUNT],
      ['Deactivate', OWN_ACCOUNT],
      ['Remove administrator role', null],
    ]);
    expect(items.map(disabled)).toEqual([true, true, false]);
  });

  it('REQ-AD-083: deactivating asks for confirmation and says what happens', async () => {
    await open([ANNA, CARLA, DAN]);

    await choose(ANNA, 'Deactivate');
    expect(text(dialog()!.querySelector('mat-dialog-content'))).toBe(
      'Deactivate Anna Example? Their sessions end and they can no longer sign in. ' +
        'Their administrator role is removed.',
    );
    await click(dialog()!, 'Cancel');
    expect(dialog()).toBeNull();
    http.expectNone(accountPath(ANNA, 'deactivate'));

    await choose(DAN, 'Deactivate');
    expect(text(dialog()!.querySelector('mat-dialog-content'))).toBe(
      'Deactivate Dan Example? Their sessions end and they can no longer sign in.',
    );
    await click(dialog()!, 'Deactivate');
    const request = http.expectOne(accountPath(DAN, 'deactivate'));
    expect(request.request.method).toBe('POST');
    request.flush({ ...DAN, is_active: false });
    await settle();
    expect(cells(DAN)[2]).toBe('Deactivated');
    expect(statusText()).toBe('Dan Example is deactivated.');
  });

  it('REQ-AD-083: taking the role back asks for confirmation', async () => {
    await open([ANNA, CARLA]);
    await choose(ANNA, 'Remove administrator role');
    expect(text(dialog()!.querySelector('mat-dialog-content'))).toBe(
      'Remove the administrator role from Anna Example?',
    );
    await click(dialog()!, 'Remove role');
    const request = http.expectOne(accountPath(ANNA, 'administrator'));
    expect(request.request.method).toBe('DELETE');
    request.flush({ ...ANNA, is_administrator: false });
    await settle();
    expect(cells(ANNA)[3]).toBe('No');
  });

  it('REQ-AD-084: the temporary password is hidden, can be shown and is not kept', async () => {
    await open([CARLA]);
    await click(el, 'Create account');

    const password = field('temporary_password');
    expect(password.type).toBe('password');
    expect(password.getAttribute('autocomplete')).toBe('new-password');
    // The rules are stated below the field.
    const hint = dialog()!.querySelector('mat-hint');
    expect(text(hint)).toBe(
      'At least 12 and at most 128 characters, and not the same as the sign-in name.',
    );
    expect(password.getAttribute('aria-describedby')).toContain(hint!.id);

    type('temporary_password', PASSWORD);
    await click(dialog()!, 'Show');
    expect(field('temporary_password').type).toBe('text');
    await click(dialog()!, 'Hide');
    expect(field('temporary_password').type).toBe('password');

    // Closing without saving forgets the value.
    await click(dialog()!, 'Show');
    await click(dialog()!, 'Cancel');
    expect(dialog()).toBeNull();
    await click(el, 'Create account');
    expect([field('temporary_password').value, field('temporary_password').type]).toEqual([
      '',
      'password',
    ]);

    type('sign_in_name', ' Emre@Example.com ');
    type('display_name', ' Emre Example ');
    type('temporary_password', PASSWORD);
    await click(dialog()!, 'Create');
    const request = http.expectOne(URL);
    expect([request.request.method, request.request.body]).toEqual([
      'POST',
      {
        sign_in_name: 'Emre@Example.com',
        display_name: 'Emre Example',
        temporary_password: PASSWORD,
      },
    ]);
    const expires = '2026-12-23T09:00:00Z';
    request.flush(
      {
        ...EMRE,
        is_active: true,
        must_change_password: true,
        temporary_password_expires_at: expires,
      },
      { status: 201, statusText: 'Created' },
    );
    await settle();

    expect(dialog()).toBeNull();
    expect(statusText()).toBe(
      `Account created. Tell Emre Example the temporary password; they must change it by ${when(expires)}.`,
    );
    expect(cells(EMRE)[4]).toBe(`Yes, by ${when(expires, DAY)}`);
    // After the account is created the password is nowhere on the screen.
    expect(document.body.textContent).not.toContain(PASSWORD);
    expect([...document.querySelectorAll('input')].some((input) => input.value === PASSWORD)).toBe(
      false,
    );
  });

  it('REQ-AD-012, REQ-AD-084: a temporary password is set for one account and not shown again', async () => {
    await open([CARLA, EMRE]);
    await choose(EMRE, 'Set temporary password');
    expect(text(dialog()!.querySelector('h2'))).toBe('Set temporary password');
    expect(text(dialog()!.querySelector('.intro'))).toContain('Emre Example (emre@example.com)');
    expect(dialog()!.querySelector('input[name="sign_in_name"]')).toBeNull();
    expect(field('temporary_password').type).toBe('password');

    type('temporary_password', PASSWORD);
    await click(dialog()!, 'Set password');
    const request = http.expectOne(accountPath(EMRE, 'temporary-password'));
    expect([request.request.method, request.request.body]).toEqual([
      'PUT',
      { temporary_password: PASSWORD },
    ]);
    const expires = '2026-12-23T09:00:00Z';
    request.flush({ ...EMRE, must_change_password: true, temporary_password_expires_at: expires });
    await settle();
    expect(statusText()).toBe(
      `Temporary password set. Tell Emre Example the temporary password; they must change it by ${when(expires)}.`,
    );
    expect(document.body.textContent).not.toContain(PASSWORD);
  });

  it('REQ-AD-011: refusals of the server are shown at the field or in the dialog, which stays open', async () => {
    await open([CARLA]);
    await click(el, 'Create account');

    // Nothing is sent while a field is empty.
    await click(dialog()!, 'Create');
    expect([...dialog()!.querySelectorAll('mat-error')].map(text)).toEqual([
      'Enter a sign-in name.',
      'Enter a display name.',
      'Enter a temporary password.',
    ]);

    type('sign_in_name', 'dan@example.com');
    type('display_name', 'Dan Example');
    type('temporary_password', 'short');
    await click(dialog()!, 'Create');
    http.expectOne(URL).flush(
      {
        title: 'Unprocessable Content',
        status: 422,
        errors: [
          {
            field: 'body.temporary_password',
            message: 'The password must have at least 12 characters.',
          },
        ],
      },
      { status: 422, statusText: 'Unprocessable Content' },
    );
    await settle();
    expect([...dialog()!.querySelectorAll('mat-error')].map(text)).toEqual([
      'The password must have at least 12 characters.',
    ]);

    type('temporary_password', PASSWORD);
    await click(dialog()!, 'Create');
    http.expectOne(URL).flush(
      {
        title: 'Sign-in name taken',
        status: 409,
        detail: 'An account with this sign-in name already exists.',
      },
      { status: 409, statusText: 'Conflict' },
    );
    await settle();
    expect(alertText(dialog()!)).toBe('An account with this sign-in name already exists.');
    expect(field('sign_in_name').value).toBe('dan@example.com');
  });

  it('REQ-AD-013, REQ-AD-003: reactivating and giving the role need no confirmation', async () => {
    await open([CARLA, DAN, EMRE]);
    await choose(EMRE, 'Reactivate');
    expect(dialog()).toBeNull();
    http.expectOne(accountPath(EMRE, 'reactivate')).flush({ ...EMRE, is_active: true });
    await settle();
    expect(cells(EMRE)[2]).toBe('Active');
    expect(statusText()).toBe('Emre Example is active again.');

    await choose(DAN, 'Make administrator');
    const request = http.expectOne(accountPath(DAN, 'administrator'));
    expect(request.request.method).toBe('PUT');
    request.flush({ ...DAN, is_administrator: true });
    await settle();
    expect(cells(DAN)[3]).toBe('Yes');
    expect(statusText()).toBe('Dan Example is an administrator now.');
  });

  it('REQ-AD-004: a refusal of the server is shown and the list is read again', async () => {
    await open([ANNA, CARLA]);
    await choose(ANNA, 'Remove administrator role');
    await click(dialog()!, 'Remove role');
    http
      .expectOne(accountPath(ANNA, 'administrator'))
      .flush(
        { title: 'Last administrator', status: 409, detail: LAST_ADMINISTRATOR },
        { status: 409, statusText: 'Conflict' },
      );
    await settle();
    expect(alertText()).toBe(LAST_ADMINISTRATOR);
    expect(statusText()).toBe('');
    http.expectOne(URL).flush([ANNA, { ...CARLA, is_administrator: false }]);
    await settle();
    expect(cells(CARLA)[3]).toBe('No');
  });

  it('REQ-AD-088: a 403 shows no second message here and closes the dialog', async () => {
    await open([CARLA, DAN]);
    await choose(DAN, 'Make administrator');
    http
      .expectOne(accountPath(DAN, 'administrator'))
      .flush(NOT_ALLOWED_PROBLEM, { status: 403, statusText: 'Forbidden' });
    await settle();
    expect(alertText()).toBe('');

    await click(el, 'Create account');
    type('sign_in_name', 'emre@example.com');
    type('display_name', 'Emre Example');
    type('temporary_password', PASSWORD);
    await click(dialog()!, 'Create');
    http.expectOne(URL).flush(NOT_ALLOWED_PROBLEM, { status: 403, statusText: 'Forbidden' });
    await settle();
    expect(dialog()).toBeNull();
    expect(alertText()).toBe('');
  });

  it('REQ-AD-082: a list that cannot be loaded offers to try again', async () => {
    fixture = TestBed.createComponent(Accounts);
    el = fixture.nativeElement as HTMLElement;
    http.expectOne(URL).flush(null, { status: 503, statusText: 'Unavailable' });
    await settle();
    expect(alertText()).toContain('The accounts could not be loaded.');
    expect(el.querySelector('table')).toBeNull();

    await click(el, 'Try again');
    http.expectOne(URL).flush([CARLA]);
    await settle();
    expect(cells(CARLA)[1]).toBe('carla@example.com');
    expect(alertText()).toBe('');
  });
});
