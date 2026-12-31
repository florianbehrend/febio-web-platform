import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { signal } from '@angular/core';
import { MATERIAL_ANIMATIONS } from '@angular/material/core';
import type { ApiSchemas } from '../../../core/api/api-client';
import { AuthService } from '../../../core/auth/auth.service';
import { ANNA, CARLA, DAN, EMRE, NOT_ALLOWED_PROBLEM } from '../testing/administration-fixtures';
import { Ownership } from './ownership';
import { countsInWords, offersTransfer } from './transfer-dialog';

type Overview = ApiSchemas['OwnershipOverview'];

const URL = '/api/v1/admin/ownership';
const ACCOUNTS_URL = '/api/v1/admin/accounts';
const PREVIEW_URL = `${URL}/transfers/preview`;
const TRANSFER_URL = `${URL}/transfers`;

const EMRES = { account_id: EMRE.account_id, display_name: EMRE.display_name };
const OVERVIEW: Overview = {
  deactivated_owners: [{ ...EMRES, setups: 4, materials: 2 }],
  without_owner: { setups: 1, materials: 0 },
};
const NOTHING: Overview = { deactivated_owners: [], without_owner: { setups: 0, materials: 0 } };

function refusal(status: number, title: string, detail: string) {
  return { type: 'about:blank', title, status, detail };
}

describe('Ownership (Administration)', () => {
  let fixture: ComponentFixture<Ownership>;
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
    // A dialog or option list a test left open must not reach the next test.
    document.querySelector('.cdk-overlay-container')?.replaceChildren();
  });

  async function open(overview: Overview) {
    fixture = TestBed.createComponent(Ownership);
    el = fixture.nativeElement as HTMLElement;
    http.expectOne(URL).flush(overview);
    await settle();
  }

  async function settle() {
    await new Promise((resolve) => setTimeout(resolve));
    await fixture.whenStable();
    fixture.detectChanges();
  }

  /** The request to `url`, once the component has sent it. */
  function sent(url: string) {
    return vi.waitFor(() => http.expectOne(url));
  }

  function overlay(): HTMLElement {
    return document.querySelector('.cdk-overlay-container') as HTMLElement;
  }

  /** Text with runs of whitespace as one space. */
  function text(node: Element | null | undefined): string {
    return (node?.textContent ?? '').replace(/\s+/g, ' ').trim();
  }

  function rows(): string[][] {
    return [...el.querySelectorAll('tbody tr')].map((tr) => [...tr.children].map(text));
  }

  function button(root: ParentNode, name: string): HTMLButtonElement {
    const found = [...root.querySelectorAll('button')].find(
      (candidate) => text(candidate) === name,
    );
    if (!found) {
      throw new Error(`no button "${name}"`);
    }
    return found;
  }

  function buttons(root: ParentNode): string[] {
    return [...root.querySelectorAll('button')].map(text);
  }

  async function click(root: ParentNode, name: string) {
    button(root, name).click();
    await settle();
  }

  function dialog(): HTMLElement {
    const found = overlay().querySelector<HTMLElement>('mat-dialog-container');
    if (!found) {
      throw new Error('no dialog');
    }
    return found;
  }

  /** Opens the dialog from the row with this heading; the dialog reads the accounts. */
  async function transferFrom(owner: string, accounts = [ANNA, CARLA, DAN, EMRE]) {
    const row = [...el.querySelectorAll('tbody tr')].find((tr) =>
      text(tr.querySelector('th')).startsWith(owner),
    );
    await click(row!, 'Transfer…');
    http.expectOne(ACCOUNTS_URL).flush(accounts);
    await settle();
  }

  /** The accounts the choice of the new owner offers. */
  async function ownerOptions(): Promise<HTMLElement[]> {
    dialog().querySelector<HTMLElement>('mat-select')!.click();
    await settle();
    return [...overlay().querySelectorAll<HTMLElement>('mat-option')];
  }

  async function chooseOwner(name: string) {
    const option = (await ownerOptions()).find((candidate) => text(candidate).startsWith(name));
    option!.click();
    await settle();
  }

  async function chooseOnly(label: string) {
    const radio = [...dialog().querySelectorAll('mat-radio-button')].find(
      (candidate) => text(candidate) === label,
    );
    radio!.querySelector('input')!.click();
    await settle();
  }

  function note(): string {
    return text(dialog().querySelector('[role="status"]'));
  }

  function alertText(root: ParentNode): string {
    return text(root.querySelector('[role="alert"]'));
  }

  it('REQ-AD-086: the overview lists deactivated owners with their numbers', async () => {
    await open(OVERVIEW);

    expect(text(el.querySelector('h2'))).toBe('Items without an active owner');
    expect(text(el.querySelector('table caption'))).toBe('Items without an active owner');
    const head = [...el.querySelectorAll('thead th')];
    expect(head.map(text)).toEqual(['Owner', 'Setups', 'Materials', 'Actions']);
    expect(head.every((th) => th.getAttribute('scope') === 'col')).toBe(true);
    expect(
      [...el.querySelectorAll('tbody th')].every((th) => th.getAttribute('scope') === 'row'),
    ).toBe(true);
    // The state of the owner is a word, not a colour.
    expect(rows()).toEqual([
      ['Emre Example deactivated', '4', '2', 'Transfer…'],
      ['No owner', '1', '0', 'Transfer…'],
    ]);
    // Each "Transfer…" says in its description whose items it is about.
    for (const tr of el.querySelectorAll('tbody tr')) {
      const described = tr.querySelector('button')!.getAttribute('aria-describedby');
      expect(document.getElementById(described!)).toBe(tr.querySelector('th'));
    }
  });

  it('REQ-AD-086: the row "No owner" is left out when every item has an owner', async () => {
    await open({ ...OVERVIEW, without_owner: { setups: 0, materials: 0 } });
    expect(rows().map((row) => row[0])).toEqual(['Emre Example deactivated']);
  });

  it('REQ-AD-086: with nothing to transfer the part says so', async () => {
    await open(NOTHING);
    expect(el.querySelector('table')).toBeNull();
    expect(text(el.querySelector('.empty'))).toBe('Every item has an active owner.');
  });

  it('REQ-AD-083: the transfer states the numbers before it runs and reports them afterwards', async () => {
    await open(OVERVIEW);
    await transferFrom('Emre Example');
    expect(text(dialog().querySelector('h2'))).toBe('Transfer ownership');
    expect(text(dialog())).toContain('Items of Emre Example');
    expect(buttons(dialog())).toEqual(['Cancel', 'Continue']);

    await chooseOwner('Anna Example');
    await click(dialog(), 'Continue');
    const selection = {
      source: { kind: 'account', account_id: EMRE.account_id },
      only: null,
      to_account_id: ANNA.account_id,
    };
    const preview = await sent(PREVIEW_URL);
    expect(preview.request.body).toEqual(selection);
    preview.flush({ setups: 4, materials: 2 });
    await settle();

    // Nothing ran yet: the numbers are stated first (REQ-AD-031).
    expect(note()).toBe('4 setups and 2 materials will get the owner Anna Example.');
    expect(buttons(dialog())).toEqual(['Back', 'Transfer']);

    await click(dialog(), 'Transfer');
    const transfer = await sent(TRANSFER_URL);
    expect(transfer.request.body).toEqual(selection);
    transfer.flush({ setups: 4, materials: 2 });
    // The overview is read again at once.
    (await sent(URL)).flush({ ...OVERVIEW, deactivated_owners: [] });
    await settle();

    expect(note()).toBe('Transferred 4 setups and 2 materials.');
    expect(buttons(dialog())).toEqual(['Close']);
    expect(rows().map((row) => row[0])).toEqual(['No owner']);

    await click(dialog(), 'Close');
    expect(overlay().querySelector('mat-dialog-container')).toBeNull();
    // The row is gone, so the focus goes to the heading of the part.
    expect(document.activeElement).toBe(el.querySelector('h2'));
  });

  it('REQ-AD-083: the numbers are said in singular and plural', () => {
    expect(countsInWords({ setups: 4, materials: 2 })).toBe('4 setups and 2 materials');
    expect(countsInWords({ setups: 1, materials: 0 })).toBe('1 setup and 0 materials');
    expect(countsInWords({ setups: 0, materials: 1 })).toBe('0 setups and 1 material');
  });

  it('REQ-AD-083: "Back" leads to the choice again and nothing is transferred', async () => {
    await open(OVERVIEW);
    await transferFrom('Emre Example');
    await chooseOwner('Dan Example');
    await click(dialog(), 'Continue');
    http.expectOne(PREVIEW_URL).flush({ setups: 4, materials: 2 });
    await settle();

    await click(dialog(), 'Back');
    expect(note()).toBe('');
    expect(buttons(dialog())).toEqual(['Cancel', 'Continue']);
    expect(text(dialog().querySelector('mat-select'))).toBe('Dan Example (dan@example.com)');

    await click(dialog(), 'Cancel');
    expect(overlay().querySelector('mat-dialog-container')).toBeNull();
    // No transfer and no second read of the overview (afterEach verifies).
    expect(document.activeElement).toBe(
      el.querySelector('tbody tr')!.querySelector('button') as Element,
    );
  });

  it('REQ-AD-035: the choice of the new owner offers active accounts without the own one', async () => {
    await open(OVERVIEW);
    await transferFrom('No owner');
    expect(text(dialog())).toContain('Items without an owner');
    // Carla is signed in and Emre is deactivated.
    expect((await ownerOptions()).map(text)).toEqual([
      'Anna Example (anna@example.com)',
      'Dan Example (dan@example.com)',
    ]);
  });

  it('REQ-AD-086: without a new owner "Continue" asks for one', async () => {
    await open(OVERVIEW);
    await transferFrom('No owner');
    await click(dialog(), 'Continue');
    expect(alertText(dialog())).toBe('Choose the new owner.');
    // No preview was asked for (afterEach verifies).
  });

  it('REQ-AD-030: "only setups" and "only materials" are sent with the selection', async () => {
    await open(OVERVIEW);
    await transferFrom('No owner');
    expect([...dialog().querySelectorAll('mat-radio-button')].map(text)).toEqual([
      'All items',
      'Only setups',
      'Only materials',
    ]);
    await chooseOnly('Only setups');
    await chooseOwner('Anna Example');
    await click(dialog(), 'Continue');
    const selection = {
      source: { kind: 'no_owner' },
      only: 'setups',
      to_account_id: ANNA.account_id,
    };
    const preview = await sent(PREVIEW_URL);
    expect(preview.request.body).toEqual(selection);
    preview.flush({ setups: 1, materials: 0 });
    await settle();
    expect(note()).toBe('1 setup and 0 materials will get the owner Anna Example.');

    await click(dialog(), 'Transfer');
    const transfer = await sent(TRANSFER_URL);
    expect(transfer.request.body).toEqual(selection);
    transfer.flush({ setups: 1, materials: 0 });
    (await sent(URL)).flush(NOTHING);
    await settle();
    expect(note()).toBe('Transferred 1 setup and 0 materials.');
  });

  it('REQ-AD-032: a refused preview shows the reason in the dialog', async () => {
    await open(OVERVIEW);
    await transferFrom('Emre Example');
    await chooseOwner('Anna Example');
    await click(dialog(), 'Continue');
    http
      .expectOne(PREVIEW_URL)
      .flush(refusal(409, 'Owner is active', 'The owner of these items is active.'), {
        status: 409,
        statusText: 'Conflict',
      });
    // What the part showed was out of date: it is read again.
    (await sent(URL)).flush(NOTHING);
    await settle();

    expect(alertText(dialog())).toBe('The owner of these items is active.');
    expect(note()).toBe('');
    expect(buttons(dialog())).toEqual(['Cancel', 'Continue']);
  });

  it('REQ-AD-032: a refused transfer shows the reason and leads back to the choice', async () => {
    await open(OVERVIEW);
    await transferFrom('Emre Example');
    await chooseOwner('Dan Example');
    await click(dialog(), 'Continue');
    http.expectOne(PREVIEW_URL).flush({ setups: 4, materials: 2 });
    await settle();
    await click(dialog(), 'Transfer');
    http
      .expectOne(TRANSFER_URL)
      .flush(refusal(409, 'Account deactivated', 'Dan Example is deactivated.'), {
        status: 409,
        statusText: 'Conflict',
      });
    (await sent(URL)).flush(OVERVIEW);
    // The accounts are read again, so the deactivated one is no longer offered.
    http.expectOne(ACCOUNTS_URL).flush([ANNA, CARLA, { ...DAN, is_active: false }, EMRE]);
    await settle();

    expect(alertText(dialog())).toBe('Dan Example is deactivated.');
    expect(buttons(dialog())).toEqual(['Cancel', 'Continue']);
    expect((await ownerOptions()).map(text)).toEqual(['Anna Example (anna@example.com)']);
  });

  it('REQ-AD-086: accounts that cannot be loaded are said in the dialog', async () => {
    await open(OVERVIEW);
    const row = el.querySelector('tbody tr')!;
    await click(row, 'Transfer…');
    http.expectOne(ACCOUNTS_URL).flush(null, { status: 503, statusText: 'Unavailable' });
    await settle();
    expect(alertText(dialog())).toBe('The accounts could not be loaded. Try again');
  });

  it('REQ-AD-086: accounts that cannot be loaded can be loaded again from the dialog', async () => {
    await open(OVERVIEW);
    const row = el.querySelector('tbody tr')!;
    await click(row, 'Transfer…');
    http.expectOne(ACCOUNTS_URL).flush(null, { status: 503, statusText: 'Unavailable' });
    await settle();

    // "Continue" keeps the reason instead of asking for an owner that cannot be chosen.
    await click(dialog(), 'Continue');
    expect(alertText(dialog())).toContain('The accounts could not be loaded.');

    await click(dialog(), 'Try again');
    http.expectOne(ACCOUNTS_URL).flush([ANNA, CARLA, DAN, EMRE]);
    await settle();
    expect(alertText(dialog())).toBe('');
    expect(buttons(dialog())).not.toContain('Try again');
    await chooseOwner('Anna Example');
    await click(dialog(), 'Continue');
    (await sent(PREVIEW_URL)).flush({ setups: 4, materials: 2 });
    await settle();
    expect(note()).toBe('4 setups and 2 materials will get the owner Anna Example.');
  });

  it('REQ-AD-086: when the reload after a transfer fails the old table is not shown', async () => {
    await open(OVERVIEW);
    await transferFrom('Emre Example');
    await chooseOwner('Anna Example');
    await click(dialog(), 'Continue');
    (await sent(PREVIEW_URL)).flush({ setups: 4, materials: 2 });
    await settle();
    await click(dialog(), 'Transfer');
    (await sent(TRANSFER_URL)).flush({ setups: 4, materials: 2 });
    (await sent(URL)).flush(null, { status: 503, statusText: 'Unavailable' });
    await settle();
    await click(dialog(), 'Close');

    // No row offers a transfer from the numbers before it.
    expect(rows()).toEqual([]);
    expect(el.querySelectorAll('table')).toHaveLength(0);
    expect(alertText(el)).toContain('The items could not be loaded.');
  });

  it('REQ-AD-086: an overview that cannot be loaded offers to try again', async () => {
    fixture = TestBed.createComponent(Ownership);
    el = fixture.nativeElement as HTMLElement;
    http.expectOne(URL).flush(null, { status: 503, statusText: 'Unavailable' });
    await settle();
    expect(alertText(el)).toContain('The items could not be loaded.');

    await click(el, 'Try again');
    http.expectOne(URL).flush(OVERVIEW);
    await settle();
    expect(rows().length).toBe(2);
    expect(alertText(el)).toBe('');
  });

  it('REQ-AD-088: a 403 shows no second message here', async () => {
    fixture = TestBed.createComponent(Ownership);
    el = fixture.nativeElement as HTMLElement;
    http.expectOne(URL).flush(NOT_ALLOWED_PROBLEM, { status: 403, statusText: 'Forbidden' });
    await settle();
    expect(alertText(el)).toBe('');

    // In the dialog: it closes, as the app shows the start page with the note.
    http.verify();
    await open(OVERVIEW);
    await transferFrom('Emre Example');
    await chooseOwner('Anna Example');
    await click(dialog(), 'Continue');
    http
      .expectOne(PREVIEW_URL)
      .flush(NOT_ALLOWED_PROBLEM, { status: 403, statusText: 'Forbidden' });
    await settle();
    expect(overlay().querySelector('mat-dialog-container')).toBeNull();
  });

  it('REQ-AD-086, REQ-AD-036: a transfer is offered for an item whose owner is deactivated or missing', () => {
    const item = { owner_display_name: 'Emre Example', owner_is_active: false };
    expect(offersTransfer(item)).toBe(true);
    expect(offersTransfer({ owner_display_name: null, owner_is_active: null })).toBe(true);
    expect(offersTransfer({ ...item, owner_is_active: true })).toBe(false);
    // A predefined material has no owner and never gets one (REQ-OW-043).
    expect(
      offersTransfer({ owner_display_name: null, owner_is_active: null, predefined: true }),
    ).toBe(false);
    // An answer without the fact (an older server): only an item without an owner is certain.
    expect(offersTransfer({ owner_display_name: 'Emre Example' })).toBe(false);
    expect(offersTransfer({ owner_display_name: null })).toBe(true);
  });
});
