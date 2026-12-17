import { ApplicationRef, Component, inject, isSignal } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { MATERIAL_ANIMATIONS } from '@angular/material/core';
import { MatDialog, MatDialogRef } from '@angular/material/dialog';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import type { ApiSchemas } from '../../core/api/api-client';
import { chooseOption, shownValue } from '../../testing/mat-select';
import { BULK_MODULUS_LOW_WARNING, MODEL_LABELS, STIFFNESS_LOST_WARNING } from './material-format';
import { MaterialDialog, MaterialDialogData } from './material-dialog';
import {
  ANNAS,
  EPDM,
  NBR,
  NOT_OWNER_PROBLEM,
  validationProblem,
} from './testing/material-fixtures';

const URL = '/api/v1/materials';
const ESTIMATE_URL = `${URL}/estimate-from-hardness`;

@Component({ template: '' })
class Host {
  readonly dialog = inject(MatDialog);
}

describe('MaterialDialog', () => {
  let fixture: ComponentFixture<Host>;
  let http: HttpTestingController;
  let ref: MatDialogRef<MaterialDialog, boolean>;
  let closedWith: boolean | undefined | 'open';

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        { provide: MATERIAL_ANIMATIONS, useValue: { animationsDisabled: true } },
      ],
    });
    http = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(Host);
    closedWith = 'open';
  });

  afterEach(() => {
    http.verify();
    ref.close();
  });

  async function open(
    material: ApiSchemas['MaterialView'] | null = null,
    forbidden: () => void = () => undefined,
    ofOthers: ApiSchemas['MaterialView'][] = [],
    everyoneShown = false,
    show?: (material: ApiSchemas['MaterialView']) => void,
  ) {
    ref = fixture.componentInstance.dialog.open<MaterialDialog, MaterialDialogData, boolean>(
      MaterialDialog,
      { data: { material, forbidden, ofOthers, everyoneShown, show } },
    );
    ref.afterClosed().subscribe((result) => (closedWith = result));
    await settle();
  }

  function sent(url: string) {
    return vi.waitFor(() => http.expectOne(url));
  }

  /**
   * Set parameters of the open dialog as code would: without an event. The form is protected,
   * so the test reaches for it by name and says so if the dialog is ever restructured.
   */
  function setFromCode(parameters: Record<string, number>) {
    const dialog = ref.componentInstance as unknown as {
      form?: { controls?: { parameters?: { patchValue(value: Record<string, number>): void } } };
    };
    const group = dialog.form?.controls?.parameters;
    if (!group) {
      throw new Error('MaterialDialog no longer has form.controls.parameters: update this test');
    }
    group.patchValue(parameters);
    TestBed.inject(ApplicationRef).tick();
  }

  async function settle() {
    await new Promise((resolve) => setTimeout(resolve));
    await fixture.whenStable();
    fixture.detectChanges();
  }

  function overlay(): HTMLElement {
    return document.querySelector('.cdk-overlay-container') as HTMLElement;
  }

  function control<T extends HTMLElement = HTMLInputElement>(name: string): T {
    const found = overlay().querySelector<T>(`[name="${name}"]`);
    if (!found) {
      throw new Error(`no field "${name}"`);
    }
    return found;
  }

  function shown(name: string): boolean {
    return overlay().querySelector(`[name="${name}"]`) !== null;
  }

  /** The form field around a control: its label, unit suffix, hint and error. */
  function field(name: string): string {
    return (control(name).closest('mat-form-field')?.textContent ?? '').replace(/\s+/g, ' ');
  }

  async function type(name: string, value: string) {
    const input = control(name);
    input.value = value;
    input.dispatchEvent(new Event('input'));
    await settle();
  }

  async function choose(model: ApiSchemas['MaterialModel']) {
    await chooseOption(fixture, control<HTMLElement>('model'), MODEL_LABELS[model]);
    await settle();
  }

  async function toggleHardness() {
    (overlay().querySelector('mat-checkbox input') as HTMLInputElement).click();
    await settle();
  }

  async function save() {
    const button = [...overlay().querySelectorAll('button')].find(
      (b) => b.textContent?.trim() === 'Save',
    ) as HTMLButtonElement;
    button.click();
    await settle();
  }

  const PARAMETERS = [
    'youngs_modulus_mpa',
    'poissons_ratio',
    'c10_mpa',
    'c01_mpa',
    'c20_mpa',
    'c30_mpa',
    'bulk_modulus_mpa',
  ];

  it('REQ-SI-033: shows exactly the fields of the chosen model', async () => {
    await open();
    const visible = () => PARAMETERS.filter(shown);
    expect(await shownValue(fixture, control('model'))).toBe('Linear elastic');
    expect(visible()).toEqual(['youngs_modulus_mpa', 'poissons_ratio']);
    await choose('neo_hooke');
    expect(visible()).toEqual(['c10_mpa', 'bulk_modulus_mpa']);
    await choose('mooney_rivlin');
    expect(visible()).toEqual(['c10_mpa', 'c01_mpa', 'bulk_modulus_mpa']);
    await choose('yeoh');
    expect(visible()).toEqual(['c10_mpa', 'c20_mpa', 'c30_mpa', 'bulk_modulus_mpa']);
  });

  it('REQ-SI-044: a Yeoh material has C10, C20, C30 and the bulk modulus in MPa, with the D1 hint', async () => {
    await open();
    await choose('yeoh');
    for (const [name, label] of [
      ['c10_mpa', 'C10'],
      ['c20_mpa', 'C20'],
      ['c30_mpa', 'C30'],
      ['bulk_modulus_mpa', 'Bulk modulus'],
    ]) {
      expect(field(name)).toContain(label);
      expect(field(name)).toContain('MPa');
    }
    expect(field('bulk_modulus_mpa')).toContain('K = 2 / D1');
    await choose('mooney_rivlin');
    expect(field('bulk_modulus_mpa')).not.toContain('D1');
  });

  it('REQ-SI-044: the higher Yeoh coefficients may be negative or zero, C10 may not', async () => {
    await open();
    await choose('yeoh');
    await type('name', 'Rubber, three terms');
    await type('density_kg_m3', '1400');
    await type('c10_mpa', '-0.3901');
    await type('c20_mpa', '-0.0048');
    await type('c30_mpa', '0');
    await type('bulk_modulus_mpa', '2000');
    await save();
    expect(field('c10_mpa')).toContain('Enter a number above 0.');
    http.expectNone(URL);
    await type('c10_mpa', '0.3901');
    await save();
    const request = await sent(URL);
    expect(request.request.body).toEqual({
      name: 'Rubber, three terms',
      model: 'yeoh',
      density_kg_m3: 1400,
      parameters: { c10_mpa: 0.3901, c20_mpa: -0.0048, c30_mpa: 0, bulk_modulus_mpa: 2000 },
      estimated_from_shore_a: null,
    });
    request.flush({ ...NBR, name: 'Rubber, three terms' }, { status: 201, statusText: 'Created' });
    await settle();
    expect(closedWith).toBe(true);
  });

  describe('warnings for Yeoh values (REQ-SI-108)', () => {
    const warnings = () =>
      [...overlay().querySelectorAll('.warnings .warning span')].map((span) =>
        (span.textContent ?? '').trim(),
      );

    async function enter(c20: string, c30: string, bulk: string) {
      await open();
      await choose('yeoh');
      await type('name', 'Rubber, fitted');
      await type('density_kg_m3', '1400');
      await type('c10_mpa', '0.39');
      await type('c20_mpa', c20);
      await type('c30_mpa', c30);
      await type('bulk_modulus_mpa', bulk);
    }

    it('REQ-SI-108: the reference values show no warning', async () => {
      await enter('-0.0048', '0.0015', '2000');
      expect(warnings()).toEqual([]);
      expect(overlay().querySelector('.warnings')?.getAttribute('role')).toBe('status');
    });

    it('REQ-SI-108: warns while the values are entered and goes when they are corrected', async () => {
      await enter('-5', '-5', '0.001');
      expect(warnings()).toEqual([STIFFNESS_LOST_WARNING, BULK_MODULUS_LOW_WARNING]);
      await type('bulk_modulus_mpa', '2000');
      expect(warnings()).toEqual([STIFFNESS_LOST_WARNING]);
      await type('c20_mpa', '-0.0048');
      await type('c30_mpa', '0.0015');
      expect(warnings()).toEqual([]);
    });

    it('REQ-SI-108: a value set from code changes the warnings without another event (#125)', async () => {
      await enter('-0.0048', '0.0015', '2000');
      setFromCode({ bulk_modulus_mpa: 0.001 });
      expect(warnings()).toEqual([BULK_MODULUS_LOW_WARNING]);
      setFromCode({ bulk_modulus_mpa: 2000 });
      expect(warnings()).toEqual([]);
    });

    it('REQ-SI-108: a material with warnings is still saved', async () => {
      await enter('-5', '-5', '0.001');
      await save();
      const request = await sent(URL);
      expect(request.request.body.parameters).toEqual({
        c10_mpa: 0.39,
        c20_mpa: -5,
        c30_mpa: -5,
        bulk_modulus_mpa: 0.001,
      });
      request.flush({ ...NBR, name: 'Rubber, fitted' }, { status: 201, statusText: 'Created' });
      await settle();
      expect(closedWith).toBe(true);
    });

    it('REQ-SI-108: the other models have no warning', async () => {
      await enter('-5', '-5', '0.001');
      await choose('neo_hooke');
      expect(warnings()).toEqual([]);
    });
  });

  it('REQ-SI-040: every value it asks for has its unit', async () => {
    await open();
    expect(field('density_kg_m3')).toContain('kg/m³');
    expect(field('youngs_modulus_mpa')).toContain('MPa');
    expect(field('poissons_ratio')).not.toContain('MPa');
    await choose('mooney_rivlin');
    for (const name of ['c10_mpa', 'c01_mpa', 'bulk_modulus_mpa']) {
      expect(field(name)).toContain('MPa');
    }
    await choose('neo_hooke');
    await toggleHardness();
    expect(field('shore_a')).toContain('Shore A');
  });

  it('REQ-SI-033: saves a new material with the parameters of its model only', async () => {
    await open();
    await type('name', '  Aluminium ');
    await type('density_kg_m3', '2700');
    await type('youngs_modulus_mpa', '70000');
    await type('poissons_ratio', '0.33');
    await save();
    const request = await sent(URL);
    expect(request.request.method).toBe('POST');
    expect(request.request.body).toEqual({
      name: 'Aluminium',
      model: 'linear_elastic',
      density_kg_m3: 2700,
      parameters: { youngs_modulus_mpa: 70000, poissons_ratio: 0.33 },
      estimated_from_shore_a: null,
    });
    request.flush({ ...NBR, name: 'Aluminium' }, { status: 201, statusText: 'Created' });
    await settle();
    expect(closedWith).toBe(true);
  });

  it('REQ-SI-036: editing starts from the stored values and replaces the material', async () => {
    await open(EPDM);
    expect(control('name').value).toBe('EPDM');
    expect(await shownValue(fixture, control('model'))).toBe('Mooney-Rivlin');
    expect(control('c01_mpa').value).toBe('0.08');
    await type('c10_mpa', '0.35');
    await save();
    const request = await sent(`${URL}/${EPDM.material_id}`);
    expect(request.request.method).toBe('PUT');
    expect(request.request.body).toEqual({
      name: 'EPDM',
      model: 'mooney_rivlin',
      density_kg_m3: 1150,
      parameters: { c10_mpa: 0.35, c01_mpa: 0.08, bulk_modulus_mpa: 76 },
      estimated_from_shore_a: null,
    });
    request.flush(EPDM);
    await settle();
    expect(closedWith).toBe(true);
  });

  it('REQ-SI-034, REQ-SI-035: missing and out-of-range values are not sent', async () => {
    await open();
    await save();
    expect(field('name')).toContain('Enter a name.');
    expect(field('density_kg_m3')).toContain('Enter a number above 0.');
    expect(field('youngs_modulus_mpa')).toContain('Enter a number above 0.');
    await type('name', 'Odd');
    await type('density_kg_m3', '-5');
    await type('youngs_modulus_mpa', '0');
    await type('poissons_ratio', '0.5');
    await save();
    expect(field('density_kg_m3')).toContain('Enter a number above 0.');
    expect(field('youngs_modulus_mpa')).toContain('Enter a number above 0.');
    expect(field('poissons_ratio')).toContain('Enter a number from 0 to below 0.5.');
    http.expectNone(URL);
    expect(closedWith).toBe('open');
  });

  it('REQ-SI-034: server field errors appear under the matching inputs', async () => {
    await open(NBR);
    await save();
    (await sent(`${URL}/${NBR.material_id}`)).flush(
      validationProblem([
        { field: 'body.name', message: 'The name must not be empty.' },
        { field: 'body.density_kg_m3', message: 'Input should be greater than 0' },
        { field: 'body.parameters.c10_mpa', message: 'Input should be a finite number' },
        { field: 'body.colour', message: 'Extra inputs are not permitted' },
      ]),
      { status: 422, statusText: 'Unprocessable Content' },
    );
    await settle();
    expect(field('name')).toContain('The name must not be empty.');
    expect(field('density_kg_m3')).toContain('Input should be greater than 0');
    expect(field('c10_mpa')).toContain('Input should be a finite number');
    expect(field('bulk_modulus_mpa')).not.toContain('Input should');
    expect(overlay().querySelector('.message')?.textContent).toContain(
      'Extra inputs are not permitted',
    );
    expect(closedWith).toBe('open');
  });

  it('REQ-SI-035: a name in use is reported in the form and the values stay', async () => {
    await open(NBR);
    await type('name', 'Steel');
    await save();
    (await sent(`${URL}/${NBR.material_id}`)).flush(
      { status: 409, title: 'Conflict', detail: 'Another material already has this name.' },
      { status: 409, statusText: 'Conflict' },
    );
    await settle();
    expect(overlay().querySelector('.message')?.textContent).toContain('already has this name');
    expect(control('name').value).toBe('Steel');
    expect(closedWith).toBe('open');
  });

  const NAME_TAKEN = {
    status: 409,
    title: 'Conflict',
    detail: 'Another material already has this name. Choose a different name.',
  };

  async function saveUnderTakenName(
    name: string,
    ofOthers: ApiSchemas['MaterialView'][],
    everyoneShown = false,
    show?: (material: ApiSchemas['MaterialView']) => void,
  ) {
    await open(NBR, undefined, ofOthers, everyoneShown, show);
    await type('name', name);
    await save();
    (await sent(`${URL}/${NBR.material_id}`)).flush(NAME_TAKEN, {
      status: 409,
      statusText: 'Conflict',
    });
    await settle();
    return (overlay().querySelector('.message')?.textContent ?? '').replace(/\s+/g, ' ').trim();
  }

  it('REQ-OW-037: a name taken by a hidden material of a colleague names the owner and the switch', async () => {
    // Names are compared without letter case, as the API does (REQ-SI-035).
    const message = await saveUnderTakenName(' fkm 80 ', [ANNAS]);
    expect(message).toBe(
      'This name is used by a material of Anna Example. Turn on "Show everyone\'s" to see it, or choose a different name.',
    );
    expect(control('name').value).toBe(' fkm 80 ');
    expect(closedWith).toBe('open');
  });

  it('REQ-OW-037: a name taken by a listed material of a colleague names the owner, without the switch', async () => {
    // "Show everyone's" is on: the material is in the list, so only its owner is news.
    expect(await saveUnderTakenName('fkm 80', [ANNAS], true)).toBe(
      'This name is used by a material of Anna Example. Choose a different name.',
    );
    expect(closedWith).toBe('open');
  });

  it('REQ-OW-037: a name taken by no material of a colleague keeps the message of the API', async () => {
    // The name belongs to a material of the user's own, a predefined one or one without an owner.
    expect(await saveUnderTakenName('FKM 80', [])).toBe(NAME_TAKEN.detail);
  });

  it('REQ-OW-037: with everyone shown, a name taken by no material of a colleague keeps the message of the API', async () => {
    expect(await saveUnderTakenName('FKM 80', [], true)).toBe(NAME_TAKEN.detail);
  });

  it('REQ-OW-037: another name of a colleague does not explain the refusal', async () => {
    expect(await saveUnderTakenName('Steel', [ANNAS])).toBe(NAME_TAKEN.detail);
  });

  function showButton(): HTMLButtonElement | undefined {
    return [...overlay().querySelectorAll('button')].find(
      (b) => b.textContent?.trim() === 'Discard and show it',
    );
  }

  for (const everyoneShown of [false, true]) {
    it(`REQ-OW-038: "Discard and show it" hands over the material that has the name and closes without saving (switch ${everyoneShown ? 'on' : 'off'})`, async () => {
      const shown: ApiSchemas['MaterialView'][] = [];
      await open(NBR, undefined, [ANNAS], everyoneShown, (material) => shown.push(material));
      expect(showButton()).toBeUndefined();
      await type('name', 'fkm 80');
      await save();
      (await sent(`${URL}/${NBR.material_id}`)).flush(NAME_TAKEN, {
        status: 409,
        statusText: 'Conflict',
      });
      await settle();
      showButton()?.click();
      await settle();
      expect(shown).toEqual([ANNAS]);
      expect(closedWith).toBe(false);
    });
  }

  it('REQ-OW-038: a name clash that is not with a material of a colleague offers no such action', async () => {
    await saveUnderTakenName('FKM 80', [], false, () => undefined);
    expect(showButton()).toBeUndefined();
  });

  it('REQ-OW-038: the action goes when the next save is refused for another reason', async () => {
    await saveUnderTakenName('FKM 80', [ANNAS], false, () => undefined);
    expect(showButton()).toBeDefined();
    await type('name', 'Steel');
    await save();
    (await sent(`${URL}/${NBR.material_id}`)).flush(NAME_TAKEN, {
      status: 409,
      statusText: 'Conflict',
    });
    await settle();
    expect(showButton()).toBeUndefined();
  });

  it('REQ-OW-037: only a conflict is explained, not another refusal', async () => {
    await open(NBR, undefined, [ANNAS]);
    await type('name', 'FKM 80');
    await save();
    (await sent(`${URL}/${NBR.material_id}`)).flush(NOT_OWNER_PROBLEM, {
      status: 403,
      statusText: 'Forbidden',
    });
    await settle();
    expect(overlay().querySelector('.message')?.textContent).toContain('Only the owner');
  });

  it('REQ-SI-041: a hardness fills C10 and the bulk modulus, which stay editable', async () => {
    await open();
    expect(overlay().querySelector('mat-checkbox')).toBeNull(); // not with linear elastic
    await choose('neo_hooke');
    expect(shown('shore_a')).toBe(false);
    await toggleHardness();
    await type('shore_a', '50');
    const request = await sent(ESTIMATE_URL);
    expect(request.request.body).toEqual({ shore_a: 50 });
    request.flush({
      shore_a: 50,
      youngs_modulus_mpa: 2.46,
      c10_mpa: 0.409,
      bulk_modulus_mpa: 81.6,
    });
    await settle();
    expect(control('c10_mpa').value).toBe('0.409');
    expect(control('bulk_modulus_mpa').value).toBe('81.6');
    expect(control('c10_mpa').disabled).toBe(false);

    await type('name', 'Soft rubber');
    await type('density_kg_m3', '1400');
    expect(overlay().querySelector('.note')).toBeNull();
    await save();
    const saved = await sent(URL);
    expect(saved.request.body).toEqual({
      name: 'Soft rubber',
      model: 'neo_hooke',
      density_kg_m3: 1400,
      parameters: { c10_mpa: 0.409, bulk_modulus_mpa: 81.6 },
      estimated_from_shore_a: 50,
    });
    saved.flush(NBR, { status: 201, statusText: 'Created' });
    await settle();
  });

  async function estimateFrom50() {
    await choose('neo_hooke');
    await toggleHardness();
    await type('shore_a', '50');
    (await sent(ESTIMATE_URL)).flush({
      shore_a: 50,
      youngs_modulus_mpa: 2.46,
      c10_mpa: 0.409,
      bulk_modulus_mpa: 81.6,
    });
    await settle();
  }

  for (const [field, value] of [
    ['c10_mpa', '0.45'],
    ['bulk_modulus_mpa', '90'],
  ]) {
    it(`REQ-SI-043: a material whose ${field} was changed by hand is not stored as estimated`, async () => {
      await open();
      await estimateFrom50();
      await type('name', 'Soft rubber');
      await type('density_kg_m3', '1400');
      await type(field, value);
      expect(overlay().querySelector('.note')?.textContent).toContain('changed by hand');
      await save();
      const saved = await sent(URL);
      expect(saved.request.body.parameters[field]).toBe(Number(value));
      expect(saved.request.body.estimated_from_shore_a).toBeNull();
      saved.flush(NBR, { status: 201, statusText: 'Created' });
      await settle();
    });
  }

  it('REQ-SI-043: typing the estimated value back keeps the hardness', async () => {
    await open();
    await estimateFrom50();
    await type('name', 'Soft rubber');
    await type('density_kg_m3', '1400');
    await type('c10_mpa', '0.45');
    await type('c10_mpa', '0.409');
    expect(overlay().querySelector('.note')).toBeNull();
    await save();
    const saved = await sent(URL);
    expect(saved.request.body.estimated_from_shore_a).toBe(50);
    saved.flush(NBR, { status: 201, statusText: 'Created' });
    await settle();
  });

  it('REQ-SI-043: an estimated material keeps its hardness when only its name changes, and loses it with its coefficients', async () => {
    const estimated = { ...NBR, estimated_from_shore_a: 70 };
    await open(estimated);
    await type('name', 'NBR 70, batch 2');
    await save();
    let request = await sent(`${URL}/${NBR.material_id}`);
    expect(request.request.body.estimated_from_shore_a).toBe(70);
    request.flush(estimated);
    await settle();

    await open(estimated);
    await type('c10_mpa', '1.1');
    expect(overlay().querySelector('.note')?.textContent).toContain('changed by hand');
    await save();
    request = await sent(`${URL}/${NBR.material_id}`);
    expect(request.request.body.estimated_from_shore_a).toBeNull();
    request.flush(NBR);
    await settle();
  });

  it('REQ-SI-043: a hardness whose estimate failed is not stored', async () => {
    await open();
    await choose('neo_hooke');
    await toggleHardness();
    await type('shore_a', '50');
    (await sent(ESTIMATE_URL)).flush(null, { status: 500, statusText: 'Error' });
    await settle();
    expect(control('c10_mpa').value).toBe('');
    expect(field('shore_a')).toContain('Try again');
    await type('name', 'Rubber');
    await type('density_kg_m3', '1400');
    await type('c10_mpa', '0.5');
    await type('bulk_modulus_mpa', '100');
    await save();
    http.expectNone(URL); // the hardness field still shows the failure

    await toggleHardness(); // enter the coefficients without a hardness instead
    await save();
    const saved = await sent(URL);
    expect(saved.request.body.estimated_from_shore_a).toBeNull();
    saved.flush(NBR, { status: 201, statusText: 'Created' });
    await settle();
  });

  it('REQ-SI-042: a hardness outside 30 to 90 shows the range and is not estimated', async () => {
    await open();
    await choose('neo_hooke');
    await toggleHardness();
    for (const value of ['20', '95', '']) {
      await type('shore_a', value);
      expect(field('shore_a')).toContain('Enter a Shore A hardness from 30 to 90.');
    }
    http.expectNone(ESTIMATE_URL);
    await type('name', 'Rubber');
    await type('density_kg_m3', '1400');
    await type('c10_mpa', '0.4');
    await type('bulk_modulus_mpa', '80');
    await save();
    http.expectNone(URL); // the hardness is still invalid
  });

  // The two tests with values set from code also pass when the template calls methods, because
  // the form fields mark the dialog for checking. This one is what notices a return to methods.
  it('REQ-SI-108, REQ-SI-043: the warnings and the note are signals (#125)', async () => {
    await open();
    const dialog = ref.componentInstance as unknown as Record<string, unknown>;
    expect(isSignal(dialog['warnings'])).toBe(true);
    expect(isSignal(dialog['changedByHand'])).toBe(true);
  });

  it('REQ-SI-043: a coefficient set from code shows the note without another event (#125)', async () => {
    await open({ ...NBR, estimated_from_shore_a: 70 });
    expect(overlay().querySelector('.note')).toBeNull();
    setFromCode({ c10_mpa: 1 });
    expect(overlay().querySelector('.note')?.textContent).toContain('changed by hand');
    setFromCode({ c10_mpa: 0.92 });
    expect(overlay().querySelector('.note')).toBeNull();
  });

  it('REQ-SI-043: an estimated material opens with its hardness and loses it when switched off', async () => {
    await open({ ...NBR, estimated_from_shore_a: 70 });
    expect(control('shore_a').value).toBe('70');
    http.expectNone(ESTIMATE_URL); // the stored coefficients are not overwritten on opening
    expect(control('c10_mpa').value).toBe('0.92');
    await toggleHardness();
    expect(shown('shore_a')).toBe(false);
    await save();
    const request = await sent(`${URL}/${NBR.material_id}`);
    expect(request.request.body.estimated_from_shore_a).toBeNull();
    request.flush(NBR);
    await settle();
  });

  it('REQ-SI-043: the hardness is not kept when the model changes', async () => {
    await open({ ...NBR, estimated_from_shore_a: 70 });
    await choose('mooney_rivlin');
    expect(shown('shore_a')).toBe(false);
    await type('c01_mpa', '0.1');
    await save();
    const request = await sent(`${URL}/${NBR.material_id}`);
    expect(request.request.body.estimated_from_shore_a).toBeNull();
    expect(request.request.body.parameters).toEqual({
      c10_mpa: 0.92,
      c01_mpa: 0.1,
      bulk_modulus_mpa: 183,
    });
    request.flush(NBR);
    await settle();
  });

  it('REQ-OW-034: 403 on save shows the detail in the dialog', async () => {
    const forbidden = vi.fn();
    await open(NBR, forbidden);
    await save();
    (await sent(`${URL}/${NBR.material_id}`)).flush(NOT_OWNER_PROBLEM, {
      status: 403,
      statusText: 'Forbidden',
    });
    await settle();
    expect(overlay().querySelector('.message')?.textContent).toContain(
      'Only the owner of this material can change it. Copy it to make your own version.',
    );
    expect(control('name').value).toBe('NBR 70');
    expect(closedWith).toBe('open');
    // The library shows the material as it is now (REQ-OW-034).
    expect(forbidden).toHaveBeenCalledOnce();
  });

  describe('what explains a refused save is brought into view (REQ-SI-109)', () => {
    let scrolled: Element[];
    let original: typeof Element.prototype.scrollIntoView;

    beforeEach(() => {
      scrolled = [];
      original = Element.prototype.scrollIntoView;
      Element.prototype.scrollIntoView = function (this: Element) {
        scrolled.push(this);
      };
    });

    afterEach(() => {
      Element.prototype.scrollIntoView = original;
    });

    it('REQ-SI-109: the message of the form, when the server refuses the save', async () => {
      await saveUnderTakenName('Steel', []);
      expect(scrolled).toEqual([overlay().querySelector('.message')]);
    });

    it('REQ-SI-109, REQ-OW-038: the action under the message, when there is one', async () => {
      await saveUnderTakenName('FKM 80', [ANNAS], false, () => undefined);
      expect(scrolled).toEqual([showButton()]);
    });

    it('REQ-SI-109: the first field with a message, when the form has none', async () => {
      await open();
      await type('name', 'Odd');
      await save();
      expect(overlay().querySelector('.message')?.textContent).toBe('');
      expect(scrolled).toEqual([control('density_kg_m3').closest('mat-form-field')]);
    });

    it('REQ-SI-109: the first field the server names', async () => {
      await open(NBR);
      await save();
      (await sent(`${URL}/${NBR.material_id}`)).flush(
        validationProblem([
          { field: 'body.parameters.c10_mpa', message: 'Input should be a finite number' },
        ]),
        { status: 422, statusText: 'Unprocessable Content' },
      );
      await settle();
      expect(scrolled).toEqual([control('c10_mpa').closest('mat-form-field')]);
    });

    it('REQ-SI-109: an earlier message of the form does not stand in for a field that is now wrong', async () => {
      await saveUnderTakenName('FKM 80', [ANNAS], false, () => undefined);
      scrolled.length = 0;
      await type('name', 'FKM 81');
      await type('density_kg_m3', '');
      await save();
      expect(overlay().querySelector('.message')?.textContent).toBe('');
      expect(showButton()).toBeUndefined();
      expect(scrolled).toEqual([control('density_kg_m3').closest('mat-form-field')]);
    });

    it('REQ-SI-109: nothing moves when the material is saved', async () => {
      await open(NBR);
      await save();
      (await sent(`${URL}/${NBR.material_id}`)).flush(NBR);
      await settle();
      expect(closedWith).toBe(true);
      expect(scrolled).toEqual([]);
    });
  });

  it('keeps the values and says so when saving fails', async () => {
    await open(NBR);
    await save();
    (await sent(`${URL}/${NBR.material_id}`)).flush(null, { status: 500, statusText: 'Error' });
    await settle();
    expect(overlay().querySelector('.message')?.textContent).toContain('Could not save');
    expect(control('name').value).toBe('NBR 70');
    expect(closedWith).toBe('open');
  });
});
