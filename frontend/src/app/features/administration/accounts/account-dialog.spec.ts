import { ChangeDetectionStrategy, Component } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { MATERIAL_ANIMATIONS } from '@angular/material/core';
import { MatDialog } from '@angular/material/dialog';
import type { ApiSchemas } from '../../../core/api/api-client';
import { DAN, EMRE } from '../testing/administration-fixtures';
import { AccountDialog, AccountDialogData } from './account-dialog';

type Account = ApiSchemas['AdminAccountView'];

const URL = '/api/v1/admin/accounts';
const EMRES_PASSWORD_URL = `${URL}/${EMRE.account_id}/temporary-password`;
const PASSWORD = 'a-temporary-password-1';
const UNPROCESSABLE = { status: 422, statusText: 'Unprocessable Content' };

@Component({ template: '', changeDetection: ChangeDetectionStrategy.OnPush })
class Opener {}

// The way from the table into the dialog and back is tested in accounts.spec.ts.
describe('AccountDialog', () => {
  let fixture: ComponentFixture<Opener>;
  let http: HttpTestingController;
  let closed: ReturnType<typeof vi.fn<(account: Account | undefined) => void>>;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        { provide: MATERIAL_ANIMATIONS, useValue: { animationsDisabled: true } },
      ],
    });
    http = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(Opener);
    closed = vi.fn<(account: Account | undefined) => void>();
  });

  afterEach(() => {
    http.verify();
    // A dialog a test left open must not reach the next test.
    document.querySelector('.cdk-overlay-container')?.replaceChildren();
  });

  async function settle() {
    await new Promise((resolve) => setTimeout(resolve));
    await fixture.whenStable();
    fixture.detectChanges();
  }

  /** "Set temporary password" for an account, or "Create account" without one. */
  async function open(account: Account | null = null) {
    TestBed.inject(MatDialog)
      .open<AccountDialog, AccountDialogData, Account>(AccountDialog, { data: { account } })
      .afterClosed()
      .subscribe(closed);
    await settle();
  }

  function dialog(): HTMLElement {
    return document.querySelector<HTMLElement>('mat-dialog-container')!;
  }

  function text(node: Element | null | undefined): string {
    return (node?.textContent ?? '').replace(/\s+/g, ' ').trim();
  }

  function button(name: string): HTMLButtonElement {
    return [...dialog().querySelectorAll('button')].find((b) => text(b) === name)!;
  }

  async function click(name: string) {
    button(name).click();
    await settle();
  }

  /** Enter in a field submits the form. */
  async function pressEnter() {
    dialog()
      .querySelector('form')!
      .dispatchEvent(new Event('submit', { cancelable: true }));
    await settle();
  }

  function field(name: string): HTMLInputElement {
    return dialog().querySelector<HTMLInputElement>(`input[name="${name}"]`)!;
  }

  async function type(name: string, value: string) {
    field(name).value = value;
    field(name).dispatchEvent(new Event('input'));
    await settle();
  }

  async function fillIn() {
    await type('sign_in_name', 'dan@example.com');
    await type('display_name', 'Dan Example');
    await type('temporary_password', PASSWORD);
  }

  /** The texts that describe a field to a screen reader. */
  function described(name: string): string[] {
    const ids = field(name).getAttribute('aria-describedby') ?? '';
    return ids.split(' ').map((id) => text(document.getElementById(id)));
  }

  const errors = () => [...dialog().querySelectorAll('mat-error')].map(text);
  const alertText = () => text(dialog().querySelector('[role="alert"]'));

  it('REQ-AD-011: names of spaces only are refused at their fields and not sent', async () => {
    await open();
    await fillIn();
    await type('sign_in_name', '   ');
    await type('display_name', '  ');
    await pressEnter();
    expect(errors()).toEqual(['Enter a sign-in name.', 'Enter a display name.']);
    expect(described('sign_in_name')).toEqual(['Enter a sign-in name.']);
    expect(field('sign_in_name').getAttribute('aria-invalid')).toBe('true');
    // Nothing was sent (afterEach verifies).
  });

  it('REQ-AD-012: without a temporary password nothing is sent', async () => {
    await open(EMRE);
    await click('Set password');
    expect(errors()).toEqual(['Enter a temporary password.']);
  });

  it('REQ-AD-012: says that the sessions end and the password must be changed', async () => {
    await open(EMRE);
    expect(text(dialog().querySelector('.intro'))).toBe(
      'For Emre Example (emre@example.com). Their sessions end, and they must choose their ' +
        'own password at the next sign-in.',
    );
  });

  it('REQ-AU-052, REQ-AD-012: the rule a password breaks is shown at the field until it is corrected', async () => {
    await open(EMRE);
    await type('temporary_password', 'emre@example.com');
    await click('Set password');
    const message = 'The password must not be the same as the sign-in name.';
    http
      .expectOne(EMRES_PASSWORD_URL)
      .flush(
        { status: 422, errors: [{ field: 'body.temporary_password', message }] },
        UNPROCESSABLE,
      );
    await settle();
    expect(errors()).toEqual([message]);
    expect(described('temporary_password')).toContain(message);
    expect(closed).not.toHaveBeenCalled();

    await type('temporary_password', PASSWORD);
    expect(errors()).toEqual([]);
    await click('Set password');
    const request = http.expectOne(EMRES_PASSWORD_URL);
    expect(request.request.body).toEqual({ temporary_password: PASSWORD });
    const saved = { ...EMRE, must_change_password: true };
    request.flush(saved);
    await settle();
    expect(closed).toHaveBeenCalledExactlyOnceWith(saved);
  });

  it('REQ-AD-011, REQ-SI-092: each refused field has its own message', async () => {
    await open();
    await fillIn();
    await click('Create');
    http.expectOne(URL).flush(
      {
        status: 422,
        errors: [
          { field: 'body.sign_in_name', message: 'The sign-in name is too long.' },
          { field: 'body.display_name', message: 'The display name is too long.' },
        ],
      },
      UNPROCESSABLE,
    );
    await settle();
    expect(described('sign_in_name')).toEqual(['The sign-in name is too long.']);
    expect(described('display_name')).toEqual(['The display name is too long.']);
    expect(alertText()).toBe('');
  });

  it('REQ-SI-092: a reason for something that has no field is shown in the dialog', async () => {
    await open(EMRE);
    await type('temporary_password', PASSWORD);
    await click('Set password');
    const message = 'This is not an account.';
    http
      .expectOne(EMRES_PASSWORD_URL)
      .flush({ status: 422, errors: [{ field: 'path.account_id', message }] }, UNPROCESSABLE);
    await settle();
    expect(alertText()).toBe(message);
    expect(errors()).toEqual([]);
  });

  it('REQ-AD-011: while the account is being created it is not sent twice', async () => {
    await open();
    await fillIn();
    await click('Create');
    expect(button('Create').disabled).toBe(true);
    await pressEnter();
    // expectOne fails if Enter sent a second request.
    http.expectOne(URL).flush(DAN, { status: 201, statusText: 'Created' });
    await settle();
    expect(closed).toHaveBeenCalledExactlyOnceWith(DAN);
  });

  it('REQ-AD-011: after a failure the entries are kept and can be sent again', async () => {
    await open();
    await fillIn();
    await click('Create');
    http.expectOne(URL).flush(null, { status: 503, statusText: 'Unavailable' });
    await settle();
    expect(alertText()).toBe('Could not save. Try again.');
    expect(
      ['sign_in_name', 'display_name', 'temporary_password'].map((name) => field(name).value),
    ).toEqual(['dan@example.com', 'Dan Example', PASSWORD]);

    expect(button('Create').disabled).toBe(false);
    await click('Create');
    expect(alertText()).toBe('');
    http.expectOne(URL).flush(DAN, { status: 201, statusText: 'Created' });
    await settle();
    expect(closed).toHaveBeenCalledExactlyOnceWith(DAN);
  });

  it('REQ-AD-012: "Cancel" sets no password', async () => {
    await open(EMRE);
    await type('temporary_password', PASSWORD);
    await click('Cancel');
    expect(dialog()).toBeNull();
    expect(closed.mock.calls[0][0]).toBeFalsy();
    // Nothing was sent (afterEach verifies).
  });

  it('REQ-AD-084: the button that shows the password says what it does and does not submit', async () => {
    await open(EMRE);
    await type('temporary_password', PASSWORD);
    expect(button('Show').getAttribute('aria-label')).toBe('Show temporary password');
    await click('Show');
    expect(button('Hide').getAttribute('aria-label')).toBe('Hide temporary password');
    expect(field('temporary_password').value).toBe(PASSWORD);
    // Nothing was sent (afterEach verifies).
  });

  it('REQ-AD-089: the dialog and its fields have names', async () => {
    await open();
    const title = document.getElementById(dialog().getAttribute('aria-labelledby') ?? '');
    expect(text(title)).toBe('Create account');
    expect(
      ['sign_in_name', 'display_name', 'temporary_password'].map((name) =>
        text(field(name).labels?.[0]),
      ),
    ).toEqual(['Sign-in name', 'Display name', 'Temporary password']);
  });
});
