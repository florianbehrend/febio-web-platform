import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { MATERIAL_ANIMATIONS } from '@angular/material/core';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { provideRouter } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import type { ApiSchemas } from '../../core/api/api-client';
import { MaterialLibrary } from './material-library';
import { EPDM, NBR, RUBBER, STEEL } from './testing/material-fixtures';

const URL = '/api/v1/materials';

describe('MaterialLibrary page', () => {
  let harness: RouterTestingHarness;
  let http: HttpTestingController;
  let el: HTMLElement;

  beforeEach(async () => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        { provide: MATERIAL_ANIMATIONS, useValue: { animationsDisabled: true } },
        provideRouter([{ path: 'materials', component: MaterialLibrary }]),
      ],
    });
    http = TestBed.inject(HttpTestingController);
    harness = await RouterTestingHarness.create();
  });

  afterEach(() => http.verify());

  async function open(rows: ApiSchemas['MaterialView'][]) {
    const opened = harness.navigateByUrl('/materials', MaterialLibrary);
    (await sent(URL)).flush(rows);
    await opened;
    await settle();
    el = harness.routeNativeElement as HTMLElement;
  }

  function sent(url: string) {
    return vi.waitFor(() => http.expectOne(url));
  }

  async function settle() {
    await new Promise((resolve) => setTimeout(resolve));
    await harness.fixture.whenStable();
    harness.detectChanges();
  }

  function overlay(): HTMLElement {
    return document.querySelector('.cdk-overlay-container') as HTMLElement;
  }

  function button(root: ParentNode, label: string): HTMLButtonElement {
    const found = [...root.querySelectorAll('button')].find((candidate) => {
      const copy = candidate.cloneNode(true) as HTMLElement;
      copy.querySelectorAll('mat-icon').forEach((icon) => icon.remove());
      return copy.textContent?.trim() === label || candidate.getAttribute('aria-label') === label;
    });
    if (!found) {
      throw new Error(`no button "${label}"`);
    }
    return found;
  }

  function row(name: string): HTMLElement {
    const found = [...el.querySelectorAll<HTMLElement>('tbody tr')].find(
      (tr) => tr.querySelector('th .name')?.textContent?.trim() === name,
    );
    if (!found) {
      throw new Error(`no row "${name}"`);
    }
    return found;
  }

  /** Text with runs of whitespace as one space. */
  function text(node: Element): string {
    return (node.textContent ?? '').replace(/\s+/g, ' ').trim();
  }

  it('REQ-SI-030, REQ-SI-040: lists every material with model, values and units', async () => {
    await open([RUBBER, STEEL, EPDM, NBR]);
    expect([...el.querySelectorAll('tbody tr th .name')].map(text)).toEqual([
      'Rubber 50 Shore A',
      'Steel',
      'EPDM',
      'NBR 70',
    ]);
    const steel = text(row('Steel'));
    expect(steel).toContain('Linear elastic');
    expect(steel).toContain('7850 kg/m³');
    expect(steel).toContain('Young’s modulus 210000 MPa');
    expect(steel).toMatch(/Poisson’s ratio 0\.3(?! MPa)/); // no unit
    const epdm = text(row('EPDM'));
    expect(epdm).toContain('Mooney-Rivlin');
    expect(epdm).toContain('C10 0.3 MPa');
    expect(epdm).toContain('C01 0.08 MPa');
    expect(epdm).toContain('Bulk modulus 76 MPa');
    expect(text(row('NBR 70'))).toContain('Neo-Hooke');
  });

  it('REQ-SI-037, REQ-SI-043: labels predefined and estimated materials', async () => {
    await open([RUBBER, STEEL, NBR]);
    expect([...row('Steel').querySelectorAll('.label')].map(text)).toEqual(['predefined']);
    expect([...row('Rubber 50 Shore A').querySelectorAll('.label')].map(text)).toEqual([
      'predefined',
      'estimated from hardness (50 Shore A)',
    ]);
    expect(row('NBR 70').querySelectorAll('.label').length).toBe(0);
  });

  it('REQ-SI-037: predefined rows offer only "copy"', async () => {
    await open([RUBBER, STEEL, NBR]);
    const labels = (name: string) =>
      [...row(name).querySelectorAll('button')].map((b) => b.getAttribute('aria-label'));
    expect(labels('Steel')).toEqual(['Copy Steel']);
    expect(labels('NBR 70')).toEqual(['Edit NBR 70', 'Copy NBR 70', 'Delete NBR 70']);
  });

  it('shows an empty-state text with the primary action while there are no user materials', async () => {
    await open([RUBBER, STEEL]);
    expect(text(el)).toContain('No materials of your own yet');
    expect(button(el, 'New material')).toBeTruthy();
  });

  it('has no empty-state text once the user has a material', async () => {
    await open([RUBBER, STEEL, NBR]);
    expect(text(el)).not.toContain('No materials of your own yet');
  });

  it('REQ-SI-036: "copy" creates a copy and reads the list again', async () => {
    await open([RUBBER, STEEL]);
    button(el, 'Copy Steel').click();
    const request = await sent(`${URL}/${STEEL.material_id}/copy`);
    expect(request.request.method).toBe('POST');
    request.flush({ ...STEEL, material_id: 'x', name: 'Steel copy', predefined: false });
    (await sent(URL)).flush([RUBBER, STEEL, { ...NBR, name: 'Steel copy' }]);
    await settle();
    expect(row('Steel copy')).toBeTruthy();
  });

  it('REQ-SI-036: "delete" asks first and deletes only when confirmed', async () => {
    await open([RUBBER, STEEL, NBR]);
    button(el, 'Delete NBR 70').click();
    await settle();
    expect(overlay().textContent).toContain('NBR 70');
    expect(overlay().textContent).toContain('keep their copy');
    button(overlay(), 'Cancel').click();
    await settle();
    http.expectNone(`${URL}/${NBR.material_id}`);

    button(el, 'Delete NBR 70').click();
    await settle();
    button(overlay(), 'Delete').click();
    const request = await sent(`${URL}/${NBR.material_id}`);
    expect(request.request.method).toBe('DELETE');
    request.flush(null, { status: 204, statusText: 'No Content' });
    (await sent(URL)).flush([RUBBER, STEEL]);
    await settle();
    expect(el.querySelectorAll('tbody tr').length).toBe(2);
  });

  it('shows the reason when a change is refused', async () => {
    await open([RUBBER, STEEL]);
    button(el, 'Copy Steel').click();
    (await sent(`${URL}/${STEEL.material_id}/copy`)).flush(
      { status: 404, title: 'Not Found', detail: 'Material x does not exist.' },
      { status: 404, statusText: 'Not Found' },
    );
    (await sent(URL)).flush([RUBBER, STEEL]);
    await settle();
    expect(el.querySelector('[role="alert"]')?.textContent).toContain('does not exist');
  });

  it('offers to try again when the list cannot be loaded', async () => {
    const opened = harness.navigateByUrl('/materials', MaterialLibrary);
    (await sent(URL)).flush(null, { status: 500, statusText: 'Server Error' });
    await opened;
    await settle();
    el = harness.routeNativeElement as HTMLElement;
    expect(el.textContent).toContain('could not be loaded');
    button(el, 'Try again').click();
    (await sent(URL)).flush([STEEL]);
    await settle();
    expect(el.querySelectorAll('tbody tr').length).toBe(1);
  });

  it('REQ-SI-033, REQ-SI-036: "New material" and "edit" open the dialog and read the list after saving', async () => {
    await open([RUBBER, STEEL, NBR]);
    button(el, 'New material').click();
    await settle();
    expect(overlay().querySelector('h2')?.textContent).toContain('New material');
    button(overlay(), 'Cancel').click();
    await settle();

    button(el, 'Edit NBR 70').click();
    await settle();
    expect(overlay().querySelector('h2')?.textContent).toContain('Edit material');
    const name = overlay().querySelector('[name="name"]') as HTMLInputElement;
    expect(name.value).toBe('NBR 70');
    button(overlay(), 'Save').click();
    const request = await sent(`${URL}/${NBR.material_id}`);
    expect(request.request.method).toBe('PUT');
    request.flush({ ...NBR, version: 2 });
    (await sent(URL)).flush([RUBBER, STEEL, NBR]);
    await settle();
    expect(overlay().querySelector('h2')).toBeNull();
  });
});
