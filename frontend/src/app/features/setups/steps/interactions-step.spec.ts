import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { MATERIAL_ANIMATIONS } from '@angular/material/core';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import type { ApiSchemas } from '../../../core/api/api-client';
import { chooseOption, optionTexts } from '../../../testing/mat-select';
import { SetupStore } from '../setup.store';
import { PARTS, SETUP_ID, othersSetup, readySetup } from '../testing/setup-fixtures';
import { InteractionsStep } from './interactions-step';

const URL = `/api/v1/setups/${SETUP_ID}`;
const CONTACTS_URL = `${URL}/contacts`;
type Contact = ApiSchemas['ContactView'];
const [HOUSING, SEATING, RING] = PARTS.map((p) => p.part_id);
const WARNING =
  'A coefficient of friction above 1 is unusually high. Check that the value is intended.';

function contact(index: number, a: string, b: string, friction: number): Contact {
  return {
    contact_id: `cccccccc-0000-4000-8000-00000000000${index}`,
    part_a_id: a,
    part_b_id: b,
    friction_coefficient: friction,
    warnings: friction > 1 ? [WARNING] : [],
  };
}

describe('InteractionsStep', () => {
  let fixture: ComponentFixture<InteractionsStep>;
  let http: HttpTestingController;
  let store: SetupStore;
  let el: HTMLElement;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        { provide: MATERIAL_ANIMATIONS, useValue: { animationsDisabled: true } },
        SetupStore,
      ],
    });
    http = TestBed.inject(HttpTestingController);
    store = TestBed.inject(SetupStore);
  });

  afterEach(() => {
    http.verify();
    TestBed.resetTestingModule();
  });

  async function open(...contacts: Contact[]) {
    store.load(SETUP_ID);
    (await sent(URL)).flush(readySetup({ contacts }));
    fixture = TestBed.createComponent(InteractionsStep);
    el = fixture.nativeElement as HTMLElement;
    await settle();
  }

  function sent(url: string) {
    return vi.waitFor(() => http.expectOne(url));
  }

  async function settle() {
    await new Promise((resolve) => setTimeout(resolve));
    await fixture.whenStable();
    fixture.detectChanges();
  }

  function text(node: Element | null): string {
    return (node?.textContent ?? '').replace(/\s+/g, ' ').trim();
  }

  /** The text of the elements that describe a control. */
  function described(node: Element): string {
    return (node.getAttribute('aria-describedby') ?? '')
      .split(' ')
      .map((id) => text(document.getElementById(id)))
      .join(' ');
  }

  function button(label: string, root: ParentNode = el): HTMLButtonElement | undefined {
    return [...root.querySelectorAll('button')].find(
      (b) => b.textContent?.trim() === label || b.getAttribute('aria-label') === label,
    );
  }

  function rows(): HTMLElement[] {
    return [...el.querySelectorAll<HTMLElement>('[data-contact]')];
  }

  function form(): HTMLElement {
    return el.querySelector('form') as HTMLElement;
  }

  function control(name: string, root: ParentNode = form()): HTMLInputElement {
    return root.querySelector(`[name="${name}"]`) as HTMLInputElement;
  }

  const nameOf = (partId: string) => PARTS.find((p) => p.part_id === partId)?.name ?? partId;
  const idOf = (name: string) => PARTS.find((p) => p.name === name)?.part_id ?? name;

  /** The part IDs a part select offers (without "Choose a part…"). */
  async function offered(name: string): Promise<string[]> {
    return (await optionTexts(fixture, control(name)))
      .filter((text) => text !== 'Choose a part…')
      .map(idOf);
  }

  /** Choose a part in a select, or type into a field. */
  async function set(name: string, value: string, root: ParentNode = form()) {
    const input = control(name, root);
    if (input.tagName === 'MAT-SELECT') {
      await chooseOption(fixture, input, nameOf(value));
    } else {
      input.value = value;
      input.dispatchEvent(new Event('input'));
    }
    await settle();
  }

  async function submit() {
    form().dispatchEvent(new Event('submit', { cancelable: true }));
    await settle();
  }

  /** Answer a change and the read of the setup that follows it. */
  async function reread(...contacts: Contact[]) {
    (await sent(URL)).flush(readySetup({ contacts }));
    await settle();
  }

  it('REQ-SI-064: an empty state with the primary action', async () => {
    await open();
    expect(rows().length).toBe(0);
    expect(text(el)).toContain('No contacts yet');
    expect(el.querySelector('form')).toBeNull();
    button('Add contact')?.click();
    await settle();
    expect(el.querySelector('form')).not.toBeNull();
  });

  it('REQ-SI-060: adding a contact sends both part IDs and the friction', async () => {
    await open();
    button('Add contact')?.click();
    await settle();
    await set('part_a_id', RING);
    await set('part_b_id', HOUSING);
    await set('friction_coefficient', '0.05');
    await submit();

    const request = await sent(CONTACTS_URL);
    expect(request.request.method).toBe('POST');
    expect(request.request.body).toEqual({
      part_a_id: RING,
      part_b_id: HOUSING,
      friction_coefficient: 0.05,
    });
    const created = contact(1, HOUSING, RING, 0.05);
    request.flush(created, { status: 201, statusText: 'Created' });
    await reread(created);

    expect(rows().length).toBe(1);
    expect(el.querySelector('form')).toBeNull();
    expect(text(rows()[0])).toContain('Assembly');
    expect(text(rows()[0])).toContain('Assembly.3');
  });

  it('REQ-SI-061: the second select offers neither the first part nor an existing pair', async () => {
    await open(contact(1, HOUSING, RING, 0.05));
    button('Add contact')?.click();
    await settle();
    expect(await offered('part_a_id')).toEqual([HOUSING, SEATING, RING]);
    expect(control('part_b_id').getAttribute('aria-disabled')).toBe('true');

    await set('part_a_id', RING);
    expect(await offered('part_b_id')).toEqual([SEATING]);
    await set('part_a_id', SEATING);
    expect(await offered('part_b_id')).toEqual([HOUSING, RING]);
  });

  it('REQ-SI-061: no further contact is offered once every pair has one', async () => {
    await open(
      contact(1, HOUSING, SEATING, 0.05),
      contact(2, HOUSING, RING, 0.05),
      contact(3, SEATING, RING, 0.05),
    );
    expect(button('Add contact')?.disabled).toBe(true);
    expect(text(el)).toContain('Every pair of parts has a contact');
  });

  it('REQ-SI-061: missing parts, text and a negative friction are flagged, not sent', async () => {
    await open();
    button('Add contact')?.click();
    await settle();
    await submit();
    expect(text(form())).toContain('Choose two parts');

    await set('part_a_id', RING);
    await set('part_b_id', HOUSING);
    for (const [value, message] of [
      ['', 'Enter a number of 0 or more'],
      ['-0.1', 'Enter a number of 0 or more'],
      ['smooth', 'Enter a number of 0 or more'],
    ]) {
      await set('friction_coefficient', value);
      await submit();
      expect(text(form())).toContain(message);
    }
    http.expectNone(CONTACTS_URL);
  });

  it('REQ-SI-061: a refusal by the server is shown in the form', async () => {
    await open();
    button('Add contact')?.click();
    await settle();
    await set('part_a_id', RING);
    await set('part_b_id', HOUSING);
    await set('friction_coefficient', '0.05');
    await submit();
    const detail = 'These two parts already have a contact. Change its friction instead.';
    (await sent(CONTACTS_URL)).flush(
      { type: 'about:blank', title: 'Conflict', status: 409, detail },
      { status: 409, statusText: 'Conflict' },
    );
    await settle();
    expect(text(form())).toContain(detail);
    expect(el.querySelector('form')).not.toBeNull();
  });

  it('REQ-OW-034: a new contact refused because the setup changed owner keeps its message', async () => {
    await open();
    button('Add contact')?.click();
    await settle();
    await set('part_a_id', RING);
    await set('part_b_id', HOUSING);
    await set('friction_coefficient', '0.05');
    await submit();
    const detail =
      'Only the owner of this setup can change it. Duplicate it to make your own copy.';
    (await sent(CONTACTS_URL)).flush(
      { type: 'about:blank', title: 'Forbidden', status: 403, detail },
      { status: 403, statusText: 'Forbidden' },
    );
    await settle();
    // The setup is read again and is now read-only: the form goes, the message stays.
    (await sent(URL)).flush(othersSetup());
    await settle();
    expect(el.querySelector('form')).toBeNull();
    expect(text(el.querySelector('#contact-refusal'))).toBe(detail);
    expect(el.querySelector('#contact-refusal')?.getAttribute('role')).toBe('alert');
  });

  it('REQ-SI-062: the warning is shown above 1, in the form and in the list', async () => {
    await open(contact(1, HOUSING, RING, 1.5), contact(2, SEATING, RING, 1));
    expect(text(rows()[0])).toContain('unusually high');
    expect(text(rows()[1])).not.toContain('unusually high');

    button('Add contact')?.click();
    await settle();
    await set('friction_coefficient', '1.2');
    expect(text(form())).toContain('unusually high');
    await set('friction_coefficient', '0.9');
    expect(text(form())).not.toContain('unusually high');
  });

  it('REQ-SI-063: the friction is saved on blur or Enter', async () => {
    const first = contact(1, HOUSING, RING, 0.05);
    await open(first);
    const row = rows()[0];
    expect(control('friction', row).value).toBe('0.05');

    await set('friction', '0.01', row);
    control('friction', row).dispatchEvent(new Event('blur'));
    const request = await sent(`${CONTACTS_URL}/${first.contact_id}`);
    expect(request.request.method).toBe('PATCH');
    expect(request.request.body).toEqual({ friction_coefficient: 0.01 });
    const changed = { ...first, friction_coefficient: 0.01 };
    request.flush(changed);
    await reread(changed);

    await set('friction', '0.02', rows()[0]);
    control('friction', rows()[0]).dispatchEvent(
      new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }),
    );
    const second = await sent(`${CONTACTS_URL}/${first.contact_id}`);
    expect(second.request.body).toEqual({ friction_coefficient: 0.02 });
    second.flush({ ...first, friction_coefficient: 0.02 });
    await reread({ ...first, friction_coefficient: 0.02 });

    // An unchanged value is not sent; a wrong one is flagged at the row.
    control('friction', rows()[0]).dispatchEvent(new Event('blur'));
    await set('friction', '-1', rows()[0]);
    control('friction', rows()[0]).dispatchEvent(new Event('blur'));
    await settle();
    expect(text(rows()[0])).toContain('Enter a number of 0 or more');
    http.expectNone(`${CONTACTS_URL}/${first.contact_id}`);
  });

  it('REQ-SI-094: a friction changed while another save is running is saved after it', async () => {
    const first = contact(1, HOUSING, RING, 0.05);
    const second = contact(2, SEATING, RING, 0.05);
    await open(first, second);
    await set('friction', '0.01', rows()[0]);
    control('friction', rows()[0]).dispatchEvent(new Event('blur'));
    const one = await sent(`${CONTACTS_URL}/${first.contact_id}`);

    await set('friction', '0.02', rows()[1]);
    control('friction', rows()[1]).dispatchEvent(new Event('blur'));
    http.expectNone(`${CONTACTS_URL}/${second.contact_id}`);

    one.flush({ ...first, friction_coefficient: 0.01 });
    const two = await sent(`${CONTACTS_URL}/${second.contact_id}`);
    expect(two.request.body).toEqual({ friction_coefficient: 0.02 });
    const after = [
      { ...first, friction_coefficient: 0.01 },
      { ...second, friction_coefficient: 0.02 },
    ];
    two.flush(after[1]);
    await settle();
    for (const read of http.match(URL)) {
      read.flush(readySetup({ contacts: after }));
    }
    await settle();
    expect(control('friction', rows()[1]).value).toBe('0.02');
  });

  it('REQ-SI-094: an unchanged row left during a save does not hold back a changed one', async () => {
    const first = contact(1, HOUSING, RING, 0.05);
    const second = contact(2, SEATING, RING, 0.05);
    const third = contact(3, HOUSING, SEATING, 0.05);
    await open(first, second, third);
    await set('friction', '0.01', rows()[0]);
    control('friction', rows()[0]).dispatchEvent(new Event('blur'));
    const running = await sent(`${CONTACTS_URL}/${first.contact_id}`);

    // While that save runs: focus passes through an unchanged row, then a row is changed.
    control('friction', rows()[2]).dispatchEvent(new Event('blur'));
    await set('friction', '0.02', rows()[1]);
    control('friction', rows()[1]).dispatchEvent(new Event('blur'));

    running.flush({ ...first, friction_coefficient: 0.01 });
    const changed = await sent(`${CONTACTS_URL}/${second.contact_id}`);
    expect(changed.request.body).toEqual({ friction_coefficient: 0.02 });
    const after = [
      { ...first, friction_coefficient: 0.01 },
      { ...second, friction_coefficient: 0.02 },
      third,
    ];
    changed.flush(after[1]);
    await settle();
    for (const read of http.match(URL)) {
      read.flush(readySetup({ contacts: after }));
    }
    await settle();
    http.expectNone(`${CONTACTS_URL}/${third.contact_id}`);
  });

  it('REQ-SI-060: with fewer than two parts the empty state says why nothing can be added', async () => {
    store.load(SETUP_ID);
    (await sent(URL)).flush(readySetup({ parts: PARTS.slice(0, 1) }));
    fixture = TestBed.createComponent(InteractionsStep);
    el = fixture.nativeElement as HTMLElement;
    await settle();
    expect(button('Add contact')?.disabled).toBe(true);
    expect(text(el)).toContain('A contact needs two parts.');
  });

  it('REQ-SI-095: an error is the description of the fields it is about', async () => {
    await open(contact(1, HOUSING, RING, 0.05));
    const row = rows()[0];
    await set('friction', '-1', row);
    control('friction', row).dispatchEvent(new Event('blur'));
    await settle();
    expect(described(control('friction', row))).toContain('Enter a number of 0 or more');

    button('Add contact')?.click();
    await settle();
    await submit();
    for (const name of ['part_a_id', 'part_b_id', 'friction_coefficient']) {
      expect(described(control(name))).toContain('Choose two parts');
    }
  });

  it('REQ-SI-063: a contact can be deleted', async () => {
    const first = contact(1, HOUSING, RING, 0.05);
    const second = contact(2, SEATING, RING, 0.01);
    await open(first, second);
    button('Delete contact between Assembly and Assembly.3')?.click();
    const request = await sent(`${CONTACTS_URL}/${first.contact_id}`);
    expect(request.request.method).toBe('DELETE');
    request.flush(null, { status: 204, statusText: 'No Content' });
    await reread(second);
    expect(rows().length).toBe(1);
    expect(text(rows()[0])).toContain('Assembly.2');
  });

  it('REQ-SI-094: a friction entered during a save is still saved when the step is left', async () => {
    const first = contact(1, HOUSING, RING, 0.05);
    const second = contact(2, SEATING, RING, 0.05);
    await open(first, second);
    await set('friction', '0.01', rows()[0]);
    control('friction', rows()[0]).dispatchEvent(new Event('blur'));
    const one = await sent(`${CONTACTS_URL}/${first.contact_id}`);
    await set('friction', '0.02', rows()[1]);
    control('friction', rows()[1]).dispatchEvent(new Event('blur'));
    fixture.destroy(); // the user goes on to another step

    one.flush({ ...first, friction_coefficient: 0.01 });
    const two = await sent(`${CONTACTS_URL}/${second.contact_id}`);
    expect(two.request.body).toEqual({ friction_coefficient: 0.02 });
    two.flush({ ...second, friction_coefficient: 0.02 });
    await new Promise((resolve) => setTimeout(resolve));
    const after = [
      { ...first, friction_coefficient: 0.01 },
      { ...second, friction_coefficient: 0.02 },
    ];
    for (const read of http.match(URL)) {
      read.flush(readySetup({ contacts: after }));
    }
    expect(store.contacts().map((c) => c.friction_coefficient)).toEqual([0.01, 0.02]);
  });

  it('REQ-SI-087: the contact a finding led to is the one row that is marked', async () => {
    const first = contact(1, HOUSING, RING, 1.5);
    const second = contact(2, HOUSING, SEATING, 0.05);
    await open(first, second);
    const marked = () => rows().map((row) => row.classList.contains('selected'));

    store.selectContact(second.contact_id);
    await settle();
    expect(marked()).toEqual([false, true]);
    expect(store.selectedPartId()).toBe(HOUSING);

    // Selecting a part marks the rows of that part again.
    store.select(HOUSING);
    await settle();
    expect(store.selectedContactId()).toBeNull();
    expect(marked()).toEqual([true, true]);
  });

  it('REQ-SI-064: rows show both part names; focusing a row selects its first part', async () => {
    await open(contact(1, SEATING, RING, 0.05));
    const row = rows()[0];
    expect(text(row.querySelector('[data-pair]'))).toBe('Assembly.2 – Assembly.3');
    control('friction', row).dispatchEvent(new FocusEvent('focusin', { bubbles: true }));
    await settle();
    expect(store.selectedPartId()).toBe(SEATING);
  });
});
