import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { MATERIAL_ANIMATIONS } from '@angular/material/core';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { provideRouter } from '@angular/router';
import type { ApiSchemas } from '../../../core/api/api-client';
import { chooseOption, optionTexts, shownValue } from '../../../testing/mat-select';
import { ANNAS, NBR, OLD, RUBBER, STEEL } from '../../materials/testing/material-fixtures';
import { SetupStore } from '../setup.store';
import { PARTS, SETUP_ID, readySetup } from '../testing/setup-fixtures';
import { MaterialsStep } from './materials-step';

const URL = `/api/v1/setups/${SETUP_ID}`;
const LIBRARY_URL = '/api/v1/materials';
type Assignment = ApiSchemas['MaterialAssignment'];

function assignment(
  material: ApiSchemas['MaterialView'],
  libraryState: Assignment['library_state'] = 'current',
): Assignment {
  return {
    name: material.name,
    model: material.model,
    density_kg_m3: material.density_kg_m3,
    parameters: material.parameters,
    estimated_from_shore_a: material.estimated_from_shore_a,
    source_material_id: material.material_id,
    library_state: libraryState,
  };
}

describe('MaterialsStep', () => {
  let fixture: ComponentFixture<MaterialsStep>;
  let http: HttpTestingController;
  let store: SetupStore;
  let el: HTMLElement;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        provideRouter([]),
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

  /** Parts 1 to 3 with the given materials. */
  function setupWith(...materials: (Assignment | null)[]) {
    return readySetup({
      parts: PARTS.map((part, i) => ({ ...part, material: materials[i] ?? null })),
    });
  }

  async function open(setup = setupWith(), library = [RUBBER, STEEL, NBR]) {
    store.load(SETUP_ID);
    (await sent(URL)).flush(setup);
    fixture = TestBed.createComponent(MaterialsStep);
    el = fixture.nativeElement as HTMLElement;
    (await sent(LIBRARY_URL)).flush(library);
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

  function card(index: number): HTMLElement {
    return el.querySelectorAll<HTMLElement>('[data-part]')[index];
  }

  function text(node: Element): string {
    return (node.textContent ?? '').replace(/\s+/g, ' ').trim();
  }

  function select(index: number): HTMLElement {
    return card(index).querySelector('mat-select') as HTMLElement;
  }

  /** What the select of a part shows: the chosen material, or the placeholder. */
  function shown(index: number): Promise<string> {
    return shownValue(fixture, select(index));
  }

  function button(root: ParentNode, label: string): HTMLButtonElement | undefined {
    return [...root.querySelectorAll('button')].find((b) => b.textContent?.trim() === label);
  }

  async function chooseMaterial(index: number, material: { name: string }) {
    await chooseOption(fixture, select(index), material.name);
    await settle();
  }

  const materialUrl = (index: number) => `${URL}/parts/${PARTS[index].part_id}/material`;

  it('REQ-SI-047, REQ-SI-040: each part shows its material with units, or "none"', async () => {
    await open(setupWith(assignment(STEEL), null, assignment(RUBBER)));
    expect(el.querySelectorAll('[data-part]').length).toBe(3);
    const steel = text(card(0));
    expect(steel).toContain('Assembly');
    expect(steel).toContain('Steel');
    expect(steel).toContain('Linear elastic');
    expect(steel).toContain('Density 7850 kg/m³');
    expect(steel).toContain('Young’s modulus 210000 MPa');
    expect(steel).toMatch(/Poisson’s ratio 0\.3(?! MPa)/);
    expect(text(card(1))).toContain('No material assigned');
    const rubber = text(card(2));
    expect(rubber).toContain('C10 0.409 MPa');
    expect(rubber).toContain('estimated from hardness (50 Shore A)'); // REQ-SI-043
  });

  it('REQ-SI-045: the select lists the library and shows the assigned material', async () => {
    await open(setupWith(assignment(STEEL)));
    expect(await optionTexts(fixture, select(0))).toEqual(['Rubber 50 Shore A', 'Steel', 'NBR 70']);
    expect(await shown(0)).toBe('Steel');
    expect(await shown(1)).toBe('Choose a material…');
    expect(select(0).getAttribute('aria-label')).toBe('Material for Assembly');
    expect(el.querySelector('a[href="/materials"]')).not.toBeNull();
  });

  it('REQ-SI-045: choosing a material saves it at once and reads the setup again', async () => {
    await open();
    await chooseMaterial(1, NBR);
    const request = await sent(materialUrl(1));
    expect(request.request.method).toBe('PUT');
    expect(request.request.body).toEqual({ material_id: NBR.material_id });
    request.flush({ ...PARTS[1], material: assignment(NBR) });
    (await sent(URL)).flush(setupWith(null, assignment(NBR)));
    await settle();
    expect(text(card(1))).toContain('NBR 70');
    expect(text(card(1))).toContain('C10 0.92 MPa');
    expect(await shown(1)).toBe('NBR 70');
  });

  it('REQ-SI-046: "remove" leaves the part without a material', async () => {
    await open(setupWith(assignment(STEEL)));
    expect(button(card(1), 'Remove material')).toBeUndefined();
    button(card(0), 'Remove material')?.click();
    const request = await sent(materialUrl(0));
    expect(request.request.method).toBe('DELETE');
    request.flush({ ...PARTS[0], material: null });
    (await sent(URL)).flush(setupWith());
    await settle();
    expect(text(card(0))).toContain('No material assigned');
    expect(await shown(0)).toBe('Choose a material…');
  });

  it('REQ-SI-039, REQ-SI-049: a changed library material shows a note with the update action', async () => {
    const edited = { ...NBR, parameters: { c10_mpa: 1.1, bulk_modulus_mpa: 219 }, version: 2 };
    await open(setupWith(assignment(STEEL), assignment(NBR, 'changed')), [RUBBER, STEEL, edited]);
    expect(card(0).querySelector('.note')).toBeNull();
    expect(text(card(1))).toContain('The library version has changed');
    expect(text(card(1))).toContain('C10 0.92 MPa'); // the part keeps its copy (REQ-SI-038)

    button(card(1), 'Update to library version')?.click();
    const request = await sent(materialUrl(1));
    expect(request.request.method).toBe('PUT');
    expect(request.request.body).toEqual({ material_id: NBR.material_id });
    request.flush({ ...PARTS[1], material: assignment(edited) });
    (await sent(URL)).flush(setupWith(assignment(STEEL), assignment(edited)));
    await settle();
    expect(text(card(1))).toContain('C10 1.1 MPa');
    expect(card(1).querySelector('.note')).toBeNull();
  });

  it('REQ-SI-039: a material deleted from the library shows a note and keeps its values', async () => {
    await open(setupWith(assignment(NBR, 'deleted')), [RUBBER, STEEL]);
    expect(text(card(0))).toContain('deleted from the library');
    expect(text(card(0))).toContain('C10 0.92 MPa');
    expect(button(card(0), 'Update to library version')).toBeUndefined();
    expect(await shown(0)).toBe('Choose a material…'); // nothing of the library is selected
  });

  it('shows the reason at the part when saving is refused, and keeps the old material', async () => {
    await open(setupWith(assignment(STEEL)));
    await chooseMaterial(0, NBR);
    (await sent(materialUrl(0))).flush(
      {
        status: 422,
        errors: [{ field: 'body.material_id', message: 'This material is not in the library.' }],
      },
      { status: 422, statusText: 'Unprocessable Content' },
    );
    await settle();
    expect(card(0).querySelector('[role="alert"]')?.textContent).toContain('not in the library');
    expect(text(card(0))).toContain('Young’s modulus');
    expect(await shown(0)).toBe('Steel');
    expect(card(1).querySelector('[role="alert"]')?.textContent?.trim()).toBe('');
  });

  it('says so when the library cannot be loaded and offers to try again', async () => {
    store.load(SETUP_ID);
    (await sent(URL)).flush(setupWith(assignment(STEEL)));
    fixture = TestBed.createComponent(MaterialsStep);
    el = fixture.nativeElement as HTMLElement;
    (await sent(LIBRARY_URL)).flush(null, { status: 500, statusText: 'Error' });
    await settle();
    expect(el.textContent).toContain('The material library could not be loaded');
    expect(text(card(0))).toContain('Steel'); // what is assigned is still shown
    button(el, 'Try again')?.click();
    (await sent(LIBRARY_URL)).flush([STEEL]);
    await settle();
    expect(el.textContent).not.toContain('could not be loaded');
  });

  describe('ownership (spec 006)', () => {
    const LIBRARY = [RUBBER, STEEL, NBR, ANNAS, OLD];

    function toggle(): HTMLButtonElement {
      return el.querySelector('mat-slide-toggle button') as HTMLButtonElement;
    }

    it('REQ-OW-035: material choice filters own, unowned and predefined; switch shows all', async () => {
      await open(setupWith(), LIBRARY);
      expect(await optionTexts(fixture, select(0))).toEqual([
        'Rubber 50 Shore A',
        'Steel',
        'NBR 70',
        'Old silicone',
      ]);
      expect(el.querySelector('mat-slide-toggle')?.textContent).toContain("Show everyone's");
      expect(toggle().getAttribute('aria-checked')).toBe('false');
      expect(toggle().getAttribute('aria-label')).toBe("Show everyone's");
      expect(toggle().getAttribute('aria-labelledby')).toBeNull();

      toggle().click();
      await settle();
      expect(await optionTexts(fixture, select(0))).toEqual([
        'Rubber 50 Shore A',
        'Steel',
        'NBR 70',
        'FKM 80',
        'Old silicone',
      ]);
    });

    it("REQ-OW-035: a part that uses a colleague's material still shows it with the switch off", async () => {
      await open(setupWith(assignment(ANNAS)), LIBRARY);
      expect(await shown(0)).toBe('FKM 80');
    });

    it("REQ-OW-012: any material can be chosen, a colleague's too", async () => {
      await open(setupWith(), LIBRARY);
      toggle().click();
      await settle();
      await chooseMaterial(1, ANNAS);
      const request = await sent(materialUrl(1));
      expect(request.request.method).toBe('PUT');
      expect(request.request.body).toEqual({ material_id: ANNAS.material_id });
      request.flush({ ...PARTS[1], material: assignment(ANNAS) });
      (await sent(URL)).flush(setupWith(null, assignment(ANNAS)));
      await settle();
      expect(await shown(1)).toBe('FKM 80');
    });
  });
});
