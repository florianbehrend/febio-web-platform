import { ComponentFixture, TestBed } from '@angular/core/testing';
import { MATERIAL_ANIMATIONS } from '@angular/material/core';
import { chooseOption, shownValue } from '../../../testing/mat-select';
import { Vector, VectorInput } from './vector-input';

const DOWN: Vector = { x: 0, y: -4, z: 0 };

// What the Loads step sends for a movement and a force is tested in loads-step.spec.ts.
describe('VectorInput', () => {
  let fixture: ComponentFixture<VectorInput>;
  let el: HTMLElement;
  let saved: Vector[];
  let removed: number;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [{ provide: MATERIAL_ANIMATIONS, useValue: { animationsDisabled: true } }],
    });
  });

  async function render(inputs: Record<string, unknown> = {}) {
    fixture = TestBed.createComponent(VectorInput);
    saved = [];
    removed = 0;
    fixture.componentInstance.save.subscribe((vector) => saved.push(vector));
    fixture.componentInstance.remove.subscribe(() => (removed += 1));
    el = fixture.nativeElement as HTMLElement;
    await change({ label: 'Movement', unit: 'mm', context: 'Seal', ...inputs });
  }

  async function change(inputs: Record<string, unknown>) {
    for (const [name, value] of Object.entries(inputs)) {
      fixture.componentRef.setInput(name, value);
    }
    await fixture.whenStable();
  }

  function text(node: Element | null | undefined): string {
    return (node?.textContent ?? '').replace(/\s+/g, ' ').trim();
  }

  function field(name: string): HTMLInputElement {
    return el.querySelector<HTMLInputElement>(`input[name="${name}"]`)!;
  }

  const axis = () => el.querySelector<HTMLElement>('mat-select')!;

  function button(name: string): HTMLButtonElement | undefined {
    return [...el.querySelectorAll('button')].find((b) => text(b) === name);
  }

  async function click(name: string) {
    button(name)!.click();
    await fixture.whenStable();
  }

  async function type(name: string, value: string) {
    field(name).value = value;
    field(name).dispatchEvent(new Event('input'));
    await fixture.whenStable();
  }

  /** Focus goes from `from` to `to`; null is somewhere outside of the group. */
  async function moveFocus(from: Element, to: Element | null = null) {
    from.dispatchEvent(new FocusEvent('focusout', { bubbles: true, relatedTarget: to }));
    await fixture.whenStable();
  }

  async function pressEnter(target: Element) {
    target.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
    await fixture.whenStable();
  }

  function described(node: Element): string {
    const ids = node.getAttribute('aria-describedby') ?? '';
    return ids
      .split(' ')
      .map((id) => text(el.querySelector(`[id="${id}"]`)))
      .join(' ');
  }

  const error = () => text(el.querySelector('[role="alert"]'));

  it.each<[string, Vector]>([
    ['+x', { x: 2, y: 0, z: 0 }],
    ['−x', { x: -2, y: 0, z: 0 }],
    ['+y', { x: 0, y: 2, z: 0 }],
    ['−y', { x: 0, y: -2, z: 0 }],
    ['+z', { x: 0, y: 0, z: 2 }],
    ['−z', { x: 0, y: 0, z: -2 }],
  ])('REQ-SI-051: a distance in %s is saved on Enter', async (direction, vector) => {
    await render();
    await chooseOption(fixture, axis(), direction);
    await type('amount', '2');
    saved = [];
    await pressEnter(field('amount'));
    expect(saved).toEqual([vector]);
  });

  it('REQ-SI-051, REQ-SI-052: switching the form keeps what was entered', async () => {
    await render();
    await chooseOption(fixture, axis(), '−z');
    await type('amount', '2.5');
    await click('Components');
    expect(['x', 'y', 'z'].map((name) => field(name).value)).toEqual(['0', '0', '-2.5']);

    await type('z', '0');
    await type('y', '3');
    await click('Axis + distance');
    expect(await shownValue(fixture, axis())).toBe('+y');
    expect(field('amount').value).toBe('3');
  });

  it('REQ-SI-053: a negative size is refused with the reason at the field until it is corrected', async () => {
    await render({ label: 'Force', unit: 'N', amountLabel: 'Size' });
    await type('amount', '-5');
    await moveFocus(field('amount'));
    const reason = 'Enter a size above 0. The axis gives the direction.';
    expect(error()).toBe(reason);
    expect(described(field('amount'))).toContain(reason);
    expect(field('amount').getAttribute('aria-invalid')).toBe('true');
    expect(saved).toEqual([]);

    await type('amount', '5');
    await moveFocus(field('amount'));
    expect(error()).toBe('');
    expect(field('amount').getAttribute('aria-invalid')).not.toBe('true');
    expect(saved).toEqual([{ x: 5, y: 0, z: 0 }]);
  });

  it('REQ-SI-094: the group is saved when the focus leaves it, not between its fields', async () => {
    await render();
    await click('Components');
    await type('x', '1');
    await moveFocus(field('x'), field('y'));
    expect(saved).toEqual([]);
    await type('y', '2');
    await moveFocus(field('y'));
    expect(saved).toEqual([{ x: 1, y: 2, z: 0 }]);
  });

  it('REQ-SI-095: Enter on a button of the group does not save the group', async () => {
    await render();
    await type('amount', '4');
    await pressEnter(button('Components')!);
    expect(saved).toEqual([]);
  });

  it('REQ-SI-094: of the entries made while a save runs, the last one is saved once after it', async () => {
    await render({ busy: true });
    await type('amount', '4');
    await moveFocus(field('amount'));
    await type('amount', '5');
    await moveFocus(field('amount'));
    expect(saved).toEqual([]);
    await change({ busy: false });
    expect(saved).toEqual([{ x: 5, y: 0, z: 0 }]);
    // The next save that ends has nothing left to send.
    await change({ value: { x: 5, y: 0, z: 0 }, busy: true });
    await change({ busy: false });
    expect(saved).toHaveLength(1);
  });

  it('REQ-SI-053, REQ-SI-094: an entry made while a save runs is still checked', async () => {
    await render({ busy: true });
    await type('amount', 'four');
    await moveFocus(field('amount'));
    await change({ busy: false });
    expect(error()).toBe('Enter a number for the distance.');
    expect(saved).toEqual([]);
  });

  it('REQ-SI-094: an entry not yet confirmed stays when the same stored value is read again', async () => {
    await render({ value: DOWN });
    await type('amount', '7');
    await change({ value: { ...DOWN } });
    expect(field('amount').value).toBe('7');

    await change({ value: { x: 0, y: 0, z: 3 } });
    expect(field('amount').value).toBe('3');
    expect(await shownValue(fixture, axis())).toBe('+z');
  });

  it('REQ-SI-055: "Remove" is offered only for a stored value and not while a save runs', async () => {
    await render();
    expect(button('Remove movement')).toBeUndefined();
    await change({ value: DOWN, busy: true });
    expect(button('Remove movement')!.disabled).toBe(true);
    await click('Remove movement');
    expect(removed).toBe(0);
    await change({ busy: false });
    await click('Remove movement');
    expect(removed).toBe(1);
  });

  it('REQ-SI-056: says when nothing is stored', async () => {
    await render({ label: 'Force', unit: 'N' });
    expect(text(el.querySelector('.stored'))).toBe('No force');
  });

  it('REQ-SI-092: the reason of the server is shown at the fields; a wrong new entry replaces it', async () => {
    const reason = 'The part is fixed in y.';
    await render();
    await click('Components');
    await change({ error: reason });
    for (const name of ['x', 'y', 'z']) {
      expect(described(field(name))).toContain(reason);
      expect(field(name).getAttribute('aria-invalid')).toBe('true');
    }
    await type('x', 'abc');
    await moveFocus(field('x'));
    expect(error()).toBe('Enter a number for x, y and z.');
  });

  it('REQ-OW-033: a setup the user may not change shows the stored value and takes no entry', async () => {
    await render({ value: DOWN, readOnly: true });
    expect(text(el.querySelector('.stored'))).toBe('4 mm in −y');
    expect(field('amount').disabled).toBe(true);
    expect(axis().getAttribute('aria-disabled')).toBe('true');
    expect(button('Components')!.disabled).toBe(true);
    expect(button('Remove movement')).toBeUndefined();
  });

  it('REQ-SI-095: the group names its part, and every control has a name', async () => {
    await render({ label: 'Force', unit: 'N', amountLabel: 'Size', context: 'Assembly.2' });
    expect(text(el.querySelector('legend'))).toBe('Force of Assembly.2');
    expect(el.querySelector('mat-button-toggle-group')!.getAttribute('aria-label')).toBe(
      'Force entered as',
    );
    expect(text(field('amount').labels?.[0])).toBe('Size');
    await click('Components');
    expect(['x', 'y', 'z'].map((name) => text(field(name).labels?.[0]))).toEqual(['x', 'y', 'z']);
  });
});
