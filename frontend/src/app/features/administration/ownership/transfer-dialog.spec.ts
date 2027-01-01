import { ChangeDetectionStrategy, Component, signal } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { MATERIAL_ANIMATIONS } from '@angular/material/core';
import { MatDialog } from '@angular/material/dialog';
import { AuthService } from '../../../core/auth/auth.service';
import { chooseOption, shownValue } from '../../../testing/mat-select';
import { ANNA, CARLA, DAN, EMRE, NOT_ALLOWED_PROBLEM } from '../testing/administration-fixtures';
import { TransferRequest, askTransfer } from './transfer-dialog';

const ACCOUNTS_URL = '/api/v1/admin/accounts';
const TRANSFER_URL = '/api/v1/admin/ownership/transfers';
const PREVIEW_URL = `${TRANSFER_URL}/preview`;

const ANNAS_OPTION = 'Anna Example (anna@example.com)';
const DANS_OPTION = 'Dan Example (dan@example.com)';
const COUNTS = { setups: 4, materials: 2 };
const FORBIDDEN = { status: 403, statusText: 'Forbidden' };

const EMRES_ITEMS: TransferRequest = {
  source: { kind: 'account', account_id: EMRE.account_id },
  what: 'Items of Emre Example',
};

@Component({ template: '', changeDetection: ChangeDetectionStrategy.OnPush })
class Opener {}

// What the screens that open the dialog show of it is tested in ownership.spec.ts.
describe('TransferDialog', () => {
  let fixture: ComponentFixture<Opener>;
  let http: HttpTestingController;
  let reload: ReturnType<typeof vi.fn<() => void>>;
  /** What `askTransfer` resolved with; undefined while the dialog is open. */
  let result: boolean | undefined;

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
    fixture = TestBed.createComponent(Opener);
    reload = vi.fn<() => void>();
    result = undefined;
  });

  afterEach(() => {
    http.verify();
    // A dialog or option list a test left open must not reach the next test.
    document.querySelector('.cdk-overlay-container')?.replaceChildren();
  });

  async function settle() {
    await new Promise((resolve) => setTimeout(resolve));
    await fixture.whenStable();
    fixture.detectChanges();
  }

  /** Opens the dialog; the request for the accounts is not answered yet. */
  async function ask(request = EMRES_ITEMS) {
    void askTransfer(TestBed.inject(MatDialog), request, reload).then((answer) => {
      result = answer;
    });
    await settle();
  }

  async function open() {
    await ask();
    http.expectOne(ACCOUNTS_URL).flush([ANNA, CARLA, DAN, EMRE]);
    await settle();
  }

  function dialog(): HTMLElement | null {
    return document.querySelector<HTMLElement>('mat-dialog-container');
  }

  function text(node: Element | null | undefined): string {
    return (node?.textContent ?? '').replace(/\s+/g, ' ').trim();
  }

  function button(name: string): HTMLButtonElement {
    const found = [...dialog()!.querySelectorAll('button')].find((b) => text(b) === name);
    if (!found) {
      throw new Error(`no button "${name}"`);
    }
    return found;
  }

  function buttons(): string[] {
    return [...dialog()!.querySelectorAll('mat-dialog-actions button')].map(text);
  }

  async function click(name: string) {
    button(name).click();
    await settle();
  }

  function owner(): HTMLElement {
    return dialog()!.querySelector<HTMLElement>('mat-select')!;
  }

  async function chooseOwner(option: string) {
    await chooseOption(fixture, owner(), option);
    await settle();
  }

  async function chooseOnly(label: string) {
    const radio = [...dialog()!.querySelectorAll('mat-radio-button')].find(
      (candidate) => text(candidate) === label,
    );
    radio!.querySelector('input')!.click();
    await settle();
  }

  const note = () => text(dialog()!.querySelector('[role="status"]'));
  const alertText = () => text(dialog()!.querySelector('[role="alert"]'));

  /** Goes on to the stated numbers. */
  async function confirmStep(option = ANNAS_OPTION) {
    await chooseOwner(option);
    await click('Continue');
    http.expectOne(PREVIEW_URL).flush(COUNTS);
    await settle();
  }

  it('REQ-AD-031: after "Back" a changed selection is counted again and that one is transferred', async () => {
    await open();
    await chooseOnly('Only materials');
    await chooseOwner(ANNAS_OPTION);
    await click('Continue');
    const first = http.expectOne(PREVIEW_URL);
    expect(first.request.body).toEqual({
      source: EMRES_ITEMS.source,
      only: 'materials',
      to_account_id: ANNA.account_id,
    });
    first.flush({ setups: 0, materials: 2 });
    await settle();
    expect(note()).toBe('0 setups and 2 materials will get the owner Anna Example.');

    await click('Back');
    await chooseOnly('All items');
    await chooseOwner(DANS_OPTION);
    await click('Continue');
    const changed = { source: EMRES_ITEMS.source, only: null, to_account_id: DAN.account_id };
    const second = http.expectOne(PREVIEW_URL);
    expect(second.request.body).toEqual(changed);
    second.flush(COUNTS);
    await settle();
    expect(note()).toBe('4 setups and 2 materials will get the owner Dan Example.');

    await click('Transfer');
    const transfer = http.expectOne(TRANSFER_URL);
    expect(transfer.request.body).toEqual(changed);
    transfer.flush(COUNTS);
    await settle();
  });

  it('REQ-AD-083: while a transfer runs it is not sent twice and "Back" does not leave it', async () => {
    await open();
    await confirmStep();
    button('Transfer').focus();
    await click('Transfer');
    await click('Transfer');
    await click('Back');
    // expectOne fails if the second click sent a second transfer.
    const transfer = http.expectOne(TRANSFER_URL);
    expect(note()).toBe('4 setups and 2 materials will get the owner Anna Example.');
    expect(reload).not.toHaveBeenCalled();

    transfer.flush(COUNTS);
    await settle();
    expect(note()).toBe('Transferred 4 setups and 2 materials.');
    // REQ-AD-089: the focus is still on the button that was used, which closes the dialog now.
    expect(document.activeElement).toBe(button('Close'));
  });

  it('REQ-AD-083: the opener is told whether items were transferred', async () => {
    await open();
    await click('Cancel');
    expect([dialog(), result]).toEqual([null, false]);
    expect(reload).not.toHaveBeenCalled();

    await open();
    await confirmStep();
    await click('Transfer');
    http.expectOne(TRANSFER_URL).flush(COUNTS);
    await settle();
    expect(reload).toHaveBeenCalledTimes(1);
    await click('Close');
    expect([dialog(), result]).toEqual([null, true]);
  });

  it('REQ-AD-032: when the chosen owner was deactivated meanwhile, another one must be chosen', async () => {
    await open();
    await confirmStep(DANS_OPTION);
    await click('Transfer');
    http
      .expectOne(TRANSFER_URL)
      .flush(
        { title: 'Account deactivated', status: 409, detail: 'Dan Example is deactivated.' },
        { status: 409, statusText: 'Conflict' },
      );
    await settle();
    // The accounts are read again.
    http.expectOne(ACCOUNTS_URL).flush([ANNA, CARLA, { ...DAN, is_active: false }, EMRE]);
    await settle();
    expect(alertText()).toBe('Dan Example is deactivated.');

    // Dan is not sent again (afterEach verifies).
    await click('Continue');
    expect(alertText()).toBe('Choose the new owner.');

    await chooseOwner(ANNAS_OPTION);
    expect(alertText()).toBe('');
    await click('Continue');
    const preview = http.expectOne(PREVIEW_URL);
    expect(preview.request.body.to_account_id).toBe(ANNA.account_id);
    preview.flush(COUNTS);
    await settle();
    expect(buttons()).toEqual(['Back', 'Transfer']);
  });

  it('REQ-AD-032: a reason the server gives for a field is shown in the dialog', async () => {
    await open();
    await chooseOwner(ANNAS_OPTION);
    await click('Continue');
    const message = 'This account does not exist.';
    http
      .expectOne(PREVIEW_URL)
      .flush(
        { status: 422, errors: [{ field: 'body.to_account_id', message }] },
        { status: 422, statusText: 'Unprocessable Content' },
      );
    await settle();
    expect(alertText()).toBe(message);
    expect(buttons()).toEqual(['Cancel', 'Continue']);
  });

  it('REQ-AD-083: a transfer that failed is not reported as done', async () => {
    await open();
    await confirmStep();
    await click('Transfer');
    http.expectOne(TRANSFER_URL).flush(null, { status: 503, statusText: 'Unavailable' });
    await settle();
    http.expectOne(ACCOUNTS_URL).flush([ANNA, CARLA, DAN, EMRE]);
    await settle();
    expect(alertText()).toBe('Could not save. Try again.');
    expect(note()).toBe('');
    // The choice is kept for the next try.
    expect(await shownValue(fixture, owner())).toBe(ANNAS_OPTION);
    await click('Cancel');
    expect(result).toBe(false);
  });

  it('REQ-AD-088: a 403 for the accounts or the transfer closes the dialog', async () => {
    await ask();
    http.expectOne(ACCOUNTS_URL).flush(NOT_ALLOWED_PROBLEM, FORBIDDEN);
    await settle();
    expect([dialog(), result]).toEqual([null, false]);

    await open();
    await confirmStep();
    await click('Transfer');
    http.expectOne(TRANSFER_URL).flush(NOT_ALLOWED_PROBLEM, FORBIDDEN);
    await settle();
    expect([dialog(), result]).toEqual([null, false]);
  });

  it('REQ-AD-089: the choices have names, and the missing owner is described at its field', async () => {
    await open();
    const named = (node: Element) =>
      (node.getAttribute('aria-labelledby') ?? '')
        .split(' ')
        .map((id) => text(document.getElementById(id)))
        .join(' ');
    expect(named(dialog()!)).toBe('Transfer ownership');
    expect(named(dialog()!.querySelector('mat-radio-group')!)).toBe('What to transfer');
    expect(named(owner())).toContain('New owner');

    await click('Continue');
    const described = owner().getAttribute('aria-describedby') ?? '';
    expect(described.split(' ').map((id) => text(document.getElementById(id)))).toContain(
      'Choose the new owner.',
    );
  });

  it('REQ-AD-089: an owner picked by typing letters is taken over when the field is left at once', async () => {
    await open();
    owner().focus();
    for (const key of 'Dan') {
      owner().dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true }));
    }
    button('Continue').focus();
    await settle();
    await click('Continue');
    const preview = http.expectOne(PREVIEW_URL);
    expect(preview.request.body.to_account_id).toBe(DAN.account_id);
    preview.flush(COUNTS);
    await settle();
  });
});
