import { ComponentFixture, TestBed } from '@angular/core/testing';
import { MATERIAL_ANIMATIONS } from '@angular/material/core';
import { RunSettingsForm, UserSettings } from './run-settings-form';

type Field = keyof UserSettings;

/** The values of the sharp-corner retry that failed. */
const LAST: UserSettings = { corner_radius_mm: 0.1, contact_penalty: 100, max_step_mm: 0.05 };

describe('RunSettingsForm', () => {
  let fixture: ComponentFixture<RunSettingsForm>;
  let el: HTMLElement;
  let runs: UserSettings[];
  let left: number;

  beforeEach(async () => {
    TestBed.configureTestingModule({
      providers: [{ provide: MATERIAL_ANIMATIONS, useValue: { animationsDisabled: true } }],
    });
    fixture = TestBed.createComponent(RunSettingsForm);
    fixture.componentRef.setInput('settings', LAST);
    runs = [];
    left = 0;
    fixture.componentInstance.runAgain.subscribe((settings) => runs.push(settings));
    fixture.componentInstance.leave.subscribe(() => left++);
    el = fixture.nativeElement as HTMLElement;
    // Focus and ID lookups need the form in the document.
    document.body.appendChild(el);
    await fixture.whenStable();
  });

  afterEach(() => fixture.destroy());

  function text(node: Element | null): string {
    return (node?.textContent ?? '').replace(/\s+/g, ' ').trim();
  }

  function field(name: Field): HTMLInputElement {
    return el.querySelector<HTMLInputElement>(`input[name="${name}"]`)!;
  }

  function values(): string[] {
    return [...el.querySelectorAll('input')].map((input) => input.value);
  }

  /** The text of the elements that describe a field, as a screen reader reads it. */
  function described(name: Field): string {
    return (field(name).getAttribute('aria-describedby') ?? '')
      .split(' ')
      .map((id) => text(document.getElementById(id)))
      .filter(Boolean)
      .join(' ');
  }

  function button(label: string): HTMLButtonElement {
    return [...el.querySelectorAll('button')].find((b) => text(b) === label)!;
  }

  async function type(name: Field, value: string) {
    field(name).value = value;
    field(name).dispatchEvent(new Event('input', { bubbles: true }));
    await fixture.whenStable();
  }

  async function blur(name: Field) {
    field(name).dispatchEvent(new Event('blur'));
    await fixture.whenStable();
  }

  async function submit() {
    button('Change settings and run again').click();
    await fixture.whenStable();
  }

  it('REQ-RN-044: exactly three fields show their unit, limits and explanation', () => {
    expect([...el.querySelectorAll('input')].map((input) => input.name)).toEqual([
      'corner_radius_mm',
      'contact_penalty',
      'max_step_mm',
    ]);
    expect([...el.querySelectorAll('mat-label')].map(text)).toEqual([
      'Corner rounding radius (mm)',
      'Contact stiffness (penalty)',
      'Largest step (mm of travel)',
    ]);
    expect(described('corner_radius_mm')).toBe(
      'Rounds sharp edges of stiff parts that the seal slides over. 0 to 0.5 mm',
    );
    expect(described('contact_penalty')).toBe(
      'Lower values let the seal slip into stiff parts a little and help the solver finish. ' +
        '10 to 1000, no unit',
    );
    expect(described('max_step_mm')).toBe(
      'Smaller steps take longer but help when the run stops at the same place. ' +
        '0.005 to 0.1 mm',
    );
  });

  it('REQ-RN-044: the fields are filled in with the values of the last attempt', async () => {
    expect(values()).toEqual(['0.1', '100', '0.05']);

    await submit();
    expect(runs).toEqual([LAST]);
  });

  it('REQ-RN-044: an entry is kept when the same last values arrive again', async () => {
    await type('contact_penalty', '50');
    fixture.componentRef.setInput('settings', { ...LAST });
    await fixture.whenStable();
    expect(values()).toEqual(['0.1', '50', '0.05']);

    // The values of another attempt replace it.
    fixture.componentRef.setInput('settings', { ...LAST, max_step_mm: 0.02 });
    await fixture.whenStable();
    expect(values()).toEqual(['0.1', '100', '0.02']);
  });

  it.each<[Field, string[], string]>([
    ['corner_radius_mm', ['-0.01', '0.51', '', 'abc'], 'Enter a number from 0 to 0.5 mm.'],
    ['contact_penalty', ['9.9', '1000.1', '', 'abc'], 'Enter a number from 10 to 1000.'],
    ['max_step_mm', ['0.0049', '0.11', '', 'abc'], 'Enter a number from 0.005 to 0.1 mm.'],
  ])(
    'REQ-RN-044: %s outside its limits shows the limit and blocks submitting',
    async (name, wrong, message) => {
      for (const value of wrong) {
        await type(name, value);
        await submit();
        expect(runs).toEqual([]);
        expect(described(name)).toContain(message);
        expect(field(name).getAttribute('aria-invalid')).toBe('true');
        expect(document.activeElement).toBe(field(name));
      }
    },
  );

  it('REQ-RN-044: the limit is shown on leaving a field and goes once the value fits', async () => {
    await type('max_step_mm', '5');
    expect(el.textContent).not.toContain('Enter a number');

    await blur('max_step_mm');
    expect(described('max_step_mm')).toContain('Enter a number from 0.005 to 0.1 mm.');
    expect(field('corner_radius_mm').getAttribute('aria-invalid')).not.toBe('true');

    await type('max_step_mm', '0.02');
    expect(el.textContent).not.toContain('Enter a number');
    expect(field('max_step_mm').getAttribute('aria-invalid')).not.toBe('true');
  });

  it.each<[string, UserSettings]>([
    ['lower', { corner_radius_mm: 0, contact_penalty: 10, max_step_mm: 0.005 }],
    ['upper', { corner_radius_mm: 0.5, contact_penalty: 1000, max_step_mm: 0.1 }],
  ])('REQ-RN-044: the %s limits themselves are accepted', async (_, limits) => {
    for (const [name, value] of Object.entries(limits)) {
      await type(name as Field, String(value));
    }
    await submit();
    expect(runs).toEqual([limits]);
  });

  it('REQ-RN-044: a decimal comma is accepted', async () => {
    await type('corner_radius_mm', '0,2');
    await submit();
    expect(runs).toEqual([{ ...LAST, corner_radius_mm: 0.2 }]);
  });

  it('REQ-RN-044: "Leave as it is" starts nothing, whatever was entered', async () => {
    await type('contact_penalty', '5');
    button('Leave as it is').click();
    await fixture.whenStable();
    expect(left).toBe(1);
    expect(runs).toEqual([]);
  });
});
