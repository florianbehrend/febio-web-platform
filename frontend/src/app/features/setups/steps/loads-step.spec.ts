import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { MATERIAL_ANIMATIONS } from '@angular/material/core';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import type { ApiSchemas } from '../../../core/api/api-client';
import { chooseOption, shownValue } from '../../../testing/mat-select';
import { SetupStore } from '../setup.store';
import { PARTS, SETUP_ID, readySetup } from '../testing/setup-fixtures';
import { LoadsStep } from './loads-step';

const URL = `/api/v1/setups/${SETUP_ID}`;
type Part = ApiSchemas['PartView'];
type Kind = 'fixation' | 'movement' | 'force';

const FIXED_Y = { x: false, y: true, z: false };
const DOWN = { dx_mm: 0, dy_mm: -4, dz_mm: 0 };
const PUSH = { fx_n: 10, fy_n: 0, fz_n: -2.5 };

describe('LoadsStep', () => {
  let fixture: ComponentFixture<LoadsStep>;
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

  /** Parts 1 to 3 with the given loads. */
  function setupWith(...loads: Partial<Part>[]) {
    return readySetup({
      parts: PARTS.map((part, i) => {
        const merged = { ...part, ...loads[i] };
        return { ...merged, held_stiff: !!merged.fixation || !!merged.movement };
      }),
    });
  }

  async function open(setup = setupWith()) {
    store.load(SETUP_ID);
    (await sent(URL)).flush(setup);
    fixture = TestBed.createComponent(LoadsStep);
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

  const url = (index: number, kind: Kind) => `${URL}/parts/${PARTS[index].part_id}/${kind}`;

  function card(index: number): HTMLElement {
    return el.querySelectorAll<HTMLElement>('[data-part]')[index];
  }

  function text(node: Element): string {
    return (node.textContent ?? '').replace(/\s+/g, ' ').trim();
  }

  function group(index: number, kind: Kind): HTMLElement {
    return card(index).querySelector(`[data-load="${kind}"]`) as HTMLElement;
  }

  function checkbox(index: number, direction: 'x' | 'y' | 'z'): HTMLInputElement {
    return group(index, 'fixation').querySelector(
      `input[type="checkbox"][name="fix-${direction}"]`,
    ) as HTMLInputElement;
  }

  function field(index: number, kind: Kind, name: string): HTMLInputElement {
    return group(index, kind).querySelector(`[name="${name}"]`) as HTMLInputElement;
  }

  /** Type into a field, or choose the option with this text in a select. */
  async function type(index: number, kind: Kind, name: string, value: string) {
    const input = field(index, kind, name);
    if (input.tagName === 'MAT-SELECT') {
      await chooseOption(fixture, input, value);
    } else {
      input.value = value;
      input.dispatchEvent(new Event('input'));
    }
    await settle();
  }

  /** Focus leaves the field group. */
  async function leave(index: number, kind: Kind) {
    group(index, kind)
      .querySelector('fieldset')
      ?.dispatchEvent(new FocusEvent('focusout', { bubbles: true, relatedTarget: null }));
    await settle();
  }

  async function mode(index: number, kind: Kind, label: string) {
    const toggle = [...group(index, kind).querySelectorAll('button')].find(
      (b) => b.textContent?.trim() === label,
    );
    toggle?.click();
    await settle();
  }

  /** The text of the elements that describe a control. */
  function described(node: Element): string {
    return (node.getAttribute('aria-describedby') ?? '')
      .split(' ')
      .map((id) => text(document.getElementById(id) ?? document.createElement('i')))
      .join(' ');
  }

  function error(index: number, kind: Kind): string {
    return text(group(index, kind).querySelector('[role="alert"]') as Element);
  }

  /** Answer a change of a part and the read of the setup that follows it. */
  async function answer(index: number, kind: Kind, loads: Partial<Part>[]) {
    const setup = setupWith(...loads);
    const request = await sent(url(index, kind));
    request.flush(setup.parts[index]);
    (await sent(URL)).flush(setup);
    await settle();
    return request.request;
  }

  it('REQ-SI-050, REQ-SI-056: each part has three checkboxes that show its fixation', async () => {
    await open(setupWith({ fixation: { x: true, y: false, z: true } }));
    expect(el.querySelectorAll('[data-part]').length).toBe(3);
    expect(text(card(0).querySelector('h3') as Element)).toContain('Assembly');
    expect((['x', 'y', 'z'] as const).map((d) => checkbox(0, d).checked)).toEqual([
      true,
      false,
      true,
    ]);
    expect((['x', 'y', 'z'] as const).map((d) => checkbox(1, d).checked)).toEqual([
      false,
      false,
      false,
    ]);
    expect(text(group(0, 'fixation'))).toContain('Fixed in x and z');
  });

  it('REQ-SI-050: checking a direction saves the fixation', async () => {
    await open();
    checkbox(1, 'y').click();
    const request = await answer(1, 'fixation', [{}, { fixation: FIXED_Y }]);
    expect(request.method).toBe('PUT');
    expect(request.body).toEqual(FIXED_Y);
    expect(checkbox(1, 'y').checked).toBe(true);

    checkbox(1, 'x').click();
    const second = await answer(1, 'fixation', [{}, { fixation: { ...FIXED_Y, x: true } }]);
    expect(second.body).toEqual({ x: true, y: true, z: false });
  });

  it('REQ-SI-050, REQ-SI-055: unchecking the last direction removes the fixation', async () => {
    await open(setupWith({ fixation: FIXED_Y }));
    checkbox(0, 'y').click();
    const request = await answer(0, 'fixation', []);
    expect(request.method).toBe('DELETE');
    expect(checkbox(0, 'y').checked).toBe(false);
  });

  it('REQ-SI-051: axis −y and a distance of 4.0 send the movement in mm', async () => {
    await open();
    expect(text(group(1, 'movement'))).toContain('mm');
    await type(1, 'movement', 'axis', '−y');
    await type(1, 'movement', 'amount', '4.0');
    await leave(1, 'movement');
    const request = await answer(1, 'movement', [{}, { movement: DOWN }]);
    expect(request.method).toBe('PUT');
    expect(request.body).toEqual({ dx_mm: 0, dy_mm: -4, dz_mm: 0 });
    // REQ-SI-056: the stored movement is listed with its direction, value and unit.
    expect(text(group(1, 'movement'))).toContain('4 mm in −y');
    expect(await shownValue(fixture, field(1, 'movement', 'axis'))).toBe('−y');
    expect(field(1, 'movement', 'amount').value).toBe('4');
  });

  it('REQ-SI-052: the components form sends its three values in N; Enter saves', async () => {
    await open();
    expect(text(group(2, 'force'))).toContain('N');
    await mode(2, 'force', 'Components');
    await type(2, 'force', 'x', '10');
    await type(2, 'force', 'z', '-2,5');
    field(2, 'force', 'z').dispatchEvent(
      new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }),
    );
    const request = await answer(2, 'force', [{}, {}, { force: PUSH }]);
    expect(request.method).toBe('PUT');
    expect(request.body).toEqual({ fx_n: 10, fy_n: 0, fz_n: -2.5 });
    expect(text(group(2, 'force'))).toContain('(10, 0, −2.5) N');
    // A stored vector along more than one axis opens in the components form.
    expect(field(2, 'force', 'x').value).toBe('10');
  });

  it('REQ-SI-053: a zero vector or text is flagged and not sent', async () => {
    await open();
    await type(0, 'movement', 'amount', 'four');
    await leave(0, 'movement');
    expect(error(0, 'movement')).toContain('number');

    await type(0, 'movement', 'amount', '0');
    await leave(0, 'movement');
    expect(error(0, 'movement')).toContain('above 0');

    await mode(0, 'force', 'Components');
    await type(0, 'force', 'x', '0');
    await type(0, 'force', 'y', '0');
    await type(0, 'force', 'z', '0');
    await leave(0, 'force');
    expect(error(0, 'force')).toContain('zero');
    await type(0, 'force', 'y', '1e');
    await leave(0, 'force');
    expect(error(0, 'force')).toContain('number');

    // Leaving an empty group is not an entry.
    await leave(1, 'movement');
    expect(error(1, 'movement')).toBe('');
    http.expectNone(() => true);
  });

  it('REQ-SI-053: a group that was not changed is not sent again', async () => {
    await open(setupWith({ movement: DOWN }));
    await leave(0, 'movement');
    http.expectNone(() => true);
  });

  it('REQ-SI-054: the reason of a refused movement is shown at the part', async () => {
    await open(setupWith({ fixation: FIXED_Y }));
    await type(0, 'movement', 'axis', '−y');
    await type(0, 'movement', 'amount', '4');
    await leave(0, 'movement');
    const detail =
      'The part is fixed in y. It cannot have a prescribed movement in that direction.';
    (await sent(url(0, 'movement'))).flush(
      { type: 'about:blank', title: 'Conflict', status: 409, detail },
      { status: 409, statusText: 'Conflict' },
    );
    await settle();
    expect(error(0, 'movement')).toBe(detail);
    // REQ-SI-095: the reason is the description of the fields it is about.
    expect(described(field(0, 'movement', 'amount'))).toContain(detail);
    expect(described(field(0, 'movement', 'axis'))).toContain(detail);
    expect(error(1, 'movement')).toBe('');
    expect(field(0, 'movement', 'amount').value).toBe('4');
  });

  it('REQ-SI-054: a refused fixation leaves the checkbox as stored', async () => {
    await open(setupWith({ movement: DOWN }));
    checkbox(0, 'y').click();
    await settle(); // the answer of a server never comes before the next rendering
    const detail = 'The part has a prescribed movement in y. It cannot be fixed in that direction.';
    (await sent(url(0, 'fixation'))).flush(
      { type: 'about:blank', title: 'Conflict', status: 409, detail },
      { status: 409, statusText: 'Conflict' },
    );
    await settle();
    expect(error(0, 'fixation')).toBe(detail);
    expect(described(checkbox(0, 'y'))).toContain(detail);
    expect(checkbox(0, 'y').checked).toBe(false);
  });

  it('REQ-SI-094: an entry made while another save is running is saved after it', async () => {
    await open();
    await type(0, 'movement', 'amount', '4');
    await leave(0, 'movement');
    const first = await sent(url(0, 'movement'));

    // The movement is still being saved when focus leaves the force.
    await type(0, 'force', 'amount', '25');
    await leave(0, 'force');
    http.expectNone(url(0, 'force'));
    expect(error(0, 'force')).toBe('');

    const moved = setupWith({ movement: { dx_mm: 4, dy_mm: 0, dz_mm: 0 } });
    first.flush(moved.parts[0]);
    const second = await sent(url(0, 'force'));
    expect(second.request.body).toEqual({ fx_n: 25, fy_n: 0, fz_n: 0 });
    const both = setupWith({
      movement: { dx_mm: 4, dy_mm: 0, dz_mm: 0 },
      force: { fx_n: 25, fy_n: 0, fz_n: 0 },
    });
    second.flush(both.parts[0]);
    await settle();
    for (const read of http.match(URL)) {
      read.flush(both);
    }
    await settle();
    expect(text(group(0, 'force'))).toContain('25 N in +x');
  });

  it('REQ-SI-055: a stored movement or force can be removed', async () => {
    await open(setupWith({ movement: DOWN, force: PUSH }));
    const remove = [...group(0, 'movement').querySelectorAll('button')].find(
      (b) => b.textContent?.trim() === 'Remove movement',
    );
    remove?.click();
    const request = await answer(0, 'movement', [{ force: PUSH }]);
    expect(request.method).toBe('DELETE');
    expect(field(0, 'movement', 'amount').value).toBe('');
    expect(
      [...group(1, 'force').querySelectorAll('button')].some((b) =>
        b.textContent?.includes('Remove'),
      ),
    ).toBe(false);
  });

  it('REQ-SI-057, REQ-SI-058: "held stiff" with a fixation or movement, not with a force', async () => {
    await open(setupWith({ fixation: FIXED_Y }, { movement: DOWN }, { force: PUSH }));
    const chips = [0, 1, 2].map((i) => card(i).querySelector<HTMLElement>('[data-held-stiff]'));
    expect(chips.map((chip) => chip?.textContent?.trim() ?? null)).toEqual([
      'held stiff',
      'held stiff',
      null,
    ]);
    const describedBy = chips[0]?.getAttribute('aria-describedby') ?? '';
    const explanation = describedBy
      .split(' ')
      .map((id) => document.getElementById(id)?.textContent ?? '')
      .join(' ');
    expect(explanation).toContain('This part keeps its shape during the simulation');
  });
});
