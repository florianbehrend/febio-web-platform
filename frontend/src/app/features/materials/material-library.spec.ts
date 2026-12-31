import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { MATERIAL_ANIMATIONS } from '@angular/material/core';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { provideRouter } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import type { ApiSchemas } from '../../core/api/api-client';
import { AuthService } from '../../core/auth/auth.service';
import {
  ANNA,
  CARLA,
  CARLAS_SESSION,
  EMRE,
} from '../administration/testing/administration-fixtures';
import { MaterialLibrary } from './material-library';
import {
  ANNAS,
  EPDM,
  NBR,
  NOT_OWNER_PROBLEM,
  OLD,
  RUBBER,
  STEEL,
} from './testing/material-fixtures';
import { STALE_PROBLEM } from '../setups/testing/setup-fixtures';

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

  afterEach(() => {
    http.verify();
    // A dialog or menu a test left open must not reach the next test.
    document.querySelector('.cdk-overlay-container')?.replaceChildren();
  });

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
    expect([...row('NBR 70').querySelectorAll('.label')].map(text)).toEqual(['Bert Example']);
  });

  it('REQ-SI-108: a row shows the warnings of its material', async () => {
    const warned = {
      ...NBR,
      model: 'yeoh' as const,
      name: 'Rubber, fitted',
      warnings: ['Check the coefficients.', 'The bulk modulus is low.'],
    };
    await open([RUBBER, STEEL, NBR, warned]);
    const shown = [...row(warned.name).querySelectorAll('.warning span')].map(text);
    expect(shown).toEqual(warned.warnings);
    expect(row(NBR.name).querySelector('.warning')).toBeNull();
  });

  it('REQ-SI-037: predefined rows offer only "copy"', async () => {
    await open([RUBBER, STEEL, NBR]);
    const labels = (name: string) =>
      [...row(name).querySelectorAll('button')].map((b) => b.getAttribute('aria-label'));
    expect(labels('Steel')).toEqual(['Copy Steel']);
    expect(labels('NBR 70')).toEqual(['Edit NBR 70', 'Copy NBR 70', 'Delete NBR 70']);
  });

  it('has no empty-state text once the user has a material', async () => {
    await open([RUBBER, STEEL, NBR]);
    expect(text(el)).not.toContain('no materials of your own yet');
  });

  describe('ownership (spec 006)', () => {
    /** NBR 70 after the administrator gave it to Anna. */
    const TAKEN_OVER = { ...NBR, owner_display_name: 'Anna Example', may_change: false };

    function names(): string[] {
      return [...el.querySelectorAll('tbody tr th .name')].map(text);
    }

    function toggle(): HTMLButtonElement {
      return el.querySelector('mat-slide-toggle button') as HTMLButtonElement;
    }

    async function showEveryone() {
      toggle().click();
      await settle();
    }

    function labels(name: string) {
      return [...row(name).querySelectorAll('button')].map((b) => b.getAttribute('aria-label'));
    }

    it('REQ-OW-030: owner label beside predefined and hardness labels', async () => {
      await open([RUBBER, STEEL, NBR, ANNAS, OLD]);
      await showEveryone();
      expect([...row('FKM 80').querySelectorAll('.label')].map(text)).toEqual(['Anna Example']);
      expect([...row('Old silicone').querySelectorAll('.label')].map(text)).toEqual(['no owner']);
      // A predefined material keeps its own label and shows no owner (REQ-OW-005).
      expect([...row('Steel').querySelectorAll('.label')].map(text)).toEqual(['predefined']);
      expect(row('Rubber 50 Shore A').querySelector('app-owner-label')?.textContent?.trim()).toBe(
        '',
      );
    });

    it('REQ-OW-031: edit and delete only when may_change; copy always', async () => {
      await open([RUBBER, STEEL, NBR, ANNAS, OLD]);
      await showEveryone();
      expect(labels('NBR 70')).toEqual(['Edit NBR 70', 'Copy NBR 70', 'Delete NBR 70']);
      expect(labels('FKM 80')).toEqual(['Copy FKM 80']);
      expect(labels('Old silicone')).toEqual(['Copy Old silicone']);
      expect(labels('Steel')).toEqual(['Copy Steel']);
    });

    it('REQ-OW-035: by default shows own, unowned and predefined materials; the switch shows all', async () => {
      await open([RUBBER, STEEL, NBR, ANNAS, OLD]);
      expect(names()).toEqual(['Rubber 50 Shore A', 'Steel', 'NBR 70', 'Old silicone']);
      expect(el.querySelector('mat-slide-toggle')?.textContent).toContain("Show everyone's");
      expect(toggle().getAttribute('aria-checked')).toBe('false');
      // Named by aria-label, not aria-labelledby: the latter crashes axe in Firefox (#70).
      expect(toggle().getAttribute('aria-label')).toBe("Show everyone's");
      expect(toggle().getAttribute('aria-labelledby')).toBeNull();

      await showEveryone();
      expect(names()).toEqual(['Rubber 50 Shore A', 'Steel', 'NBR 70', 'FKM 80', 'Old silicone']);
    });

    it('REQ-OW-036: empty-own text with predefined materials still listed', async () => {
      await open([RUBBER, STEEL, ANNAS]);
      const note = el.querySelector('[data-no-own-items]');
      expect(note?.textContent).toContain('You have no materials of your own yet.');
      expect(note?.textContent).toContain('New material');
      expect(note?.textContent).toContain('copy one');
      expect(note?.textContent).toContain("Show everyone's");
      expect(names()).toEqual(['Rubber 50 Shore A', 'Steel']);
      expect(button(el, 'New material')).toBeTruthy();

      await showEveryone();
      expect(el.querySelector('[data-no-own-items]')).toBeNull();
    });

    it('REQ-OW-034: 403 on delete shows the message and reloads', async () => {
      await open([RUBBER, STEEL, NBR]);
      button(el, 'Delete NBR 70').click();
      await settle();
      button(overlay(), 'Delete').click();
      (await sent(`${URL}/${NBR.material_id}`)).flush(NOT_OWNER_PROBLEM, {
        status: 403,
        statusText: 'Forbidden',
      });
      (await sent(URL)).flush([RUBBER, STEEL, TAKEN_OVER]);
      await settle();
      expect(el.querySelector('[role="alert"]')?.textContent).toContain(
        'Only the owner of this material can change it.',
      );
      // It is Anna's now: listed with the switch, and only to copy.
      expect(names()).not.toContain('NBR 70');
      await showEveryone();
      expect(labels('NBR 70')).toEqual(['Copy NBR 70']);
    });

    it('REQ-OW-034: 403 on save shows the message in the dialog and reloads the library', async () => {
      await open([RUBBER, STEEL, NBR]);
      button(el, 'Edit NBR 70').click();
      await settle();
      button(overlay(), 'Save').click();
      (await sent(`${URL}/${NBR.material_id}`)).flush(NOT_OWNER_PROBLEM, {
        status: 403,
        statusText: 'Forbidden',
      });
      (await sent(URL)).flush([RUBBER, STEEL, TAKEN_OVER]);
      await settle();
      expect(overlay().textContent).toContain('Only the owner of this material can change it.');
      button(overlay(), 'Cancel').click();
      await settle();
      await showEveryone();
      expect(labels('NBR 70')).toEqual(['Copy NBR 70']);
    });
  });

  it('REQ-GR-074: every row says who changed the material last', async () => {
    await open([STEEL, { ...NBR, last_changed_by: 'Anna Example' }]);
    expect(text(row('NBR 70'))).toContain('Last changed by Anna Example, ');
    expect(text(row('Steel'))).toContain('Last changed: unknown');
  });

  describe('a material that was changed in the meantime (REQ-GR-075)', () => {
    const REFUSED = { status: 412, statusText: 'Precondition Failed' };

    it('REQ-GR-075: a refused delete says who changed the material and reads the list again', async () => {
      await open([{ ...NBR, version: 7 }]);
      button(el, 'Delete NBR 70').click();
      await settle();
      button(overlay(), 'Delete').click();
      const request = await sent(`${URL}/${NBR.material_id}`);
      expect(request.request.headers.get('If-Match')).toBe('"7"');
      request.flush(STALE_PROBLEM, REFUSED);
      (await sent(URL)).flush([{ ...NBR, version: 8 }]);
      await settle();
      expect(el.querySelector('[role="alert"]')?.textContent).toMatch(
        /Bert Example changed this material .*Your change was not saved\./,
      );
    });

    it('REQ-GR-083: cancelling an edit after a lost answer reads the list again', async () => {
      await open([{ ...NBR, version: 7 }]);
      button(el, 'Edit NBR 70').click();
      await settle();
      button(overlay(), 'Save').click();
      (await sent(`${URL}/${NBR.material_id}`)).flush({}, { status: 502, statusText: 'Bad' });
      await settle();
      http.expectNone(URL); // not while the dialog is open
      button(overlay(), 'Cancel').click();
      (await sent(URL)).flush([{ ...NBR, version: 8 }]);
      await settle();
      button(el, 'Delete NBR 70').click();
      await settle();
      button(overlay(), 'Delete').click();
      const request = await sent(`${URL}/${NBR.material_id}`);
      expect(request.request.headers.get('If-Match')).toBe('"8"');
      request.flush(null, { status: 204, statusText: 'No Content' });
      (await sent(URL)).flush([]);
      await settle();
    });

    it('REQ-GR-083: a delete right after an edit names the version the edit made', async () => {
      await open([{ ...NBR, version: 7 }]);
      button(el, 'Edit NBR 70').click();
      await settle();
      button(overlay(), 'Save').click();
      (await sent(`${URL}/${NBR.material_id}`)).flush({ ...NBR, version: 8 });
      const list = await sent(URL); // not answered yet
      await settle();
      button(el, 'Delete NBR 70').click();
      await settle();
      button(overlay(), 'Delete').click();
      const request = await sent(`${URL}/${NBR.material_id}`);
      expect(request.request.headers.get('If-Match')).toBe('"8"');
      request.flush(null, { status: 204, statusText: 'No Content' });
      (await sent(URL)).flush([]);
      list.flush([{ ...NBR, version: 8 }]); // late: out of date
      await settle();
      expect(el.querySelector('tbody tr')).toBeNull();
    });

    it.each([
      { mine: false, sent: false },
      { mine: true, sent: true },
    ])('REQ-GR-083: a save after a lost answer reads the version first: %o', async (last) => {
      await open([{ ...NBR, version: 7 }]);
      button(el, 'Edit NBR 70').click();
      await settle();
      button(overlay(), 'Save').click();
      (await sent(`${URL}/${NBR.material_id}`)).flush({}, { status: 502, statusText: 'Bad' });
      await settle();
      button(overlay(), 'Save').click();
      const read = await sent(`${URL}/${NBR.material_id}`);
      expect(read.request.method).toBe('GET');
      read.flush({ ...NBR, version: 8, last_changed_by_me: last.mine });
      if (last.sent) {
        const retry = await sent(`${URL}/${NBR.material_id}`);
        expect(retry.request.headers.get('If-Match')).toBe('"8"');
        retry.flush({ ...NBR, version: 9 });
        (await sent(URL)).flush([{ ...NBR, version: 9 }]);
        await settle();
      } else {
        await settle();
        const banner = overlay().querySelector('app-stale-version-banner [role="alert"]');
        expect(banner?.textContent).toContain('Bert Example changed this material');
      }
    });

    it('REQ-GR-075: a refused save keeps the dialog; the reload closes it and reads the list', async () => {
      await open([{ ...NBR, version: 7 }]);
      button(el, 'Edit NBR 70').click();
      await settle();
      button(overlay(), 'Save').click();
      const request = await sent(`${URL}/${NBR.material_id}`);
      expect(request.request.headers.get('If-Match')).toBe('"7"');
      request.flush(STALE_PROBLEM, REFUSED);
      await settle();
      const banner = overlay().querySelector('app-stale-version-banner [role="alert"]');
      expect(banner?.textContent).toContain('Bert Example changed this material');
      expect(document.activeElement).toBe(banner);

      button(overlay(), 'Discard my changes and reload').click();
      (await sent(URL)).flush([{ ...NBR, density_kg_m3: 1300, version: 8 }]);
      await settle();
      expect(overlay().querySelector('app-material-dialog')).toBeNull();
      expect(text(row('NBR 70'))).toContain('1300');
    });
  });

  describe('a name taken by a material of a colleague (REQ-OW-037)', () => {
    const NAME_TAKEN = {
      status: 409,
      title: 'Conflict',
      detail: 'Another material already has this name. Choose a different name.',
    };

    async function create(name: string, everyone: boolean): Promise<string> {
      const dialog = await refuse(name, everyone);
      const message = text(dialog.querySelector('.message') as Element);
      button(dialog, 'Cancel').click();
      await settle();
      return message;
    }

    function toggle(): HTMLButtonElement {
      return el.querySelector('mat-slide-toggle button') as HTMLButtonElement;
    }

    /** Try to create a material under a name; the API refuses it. The dialog stays open. */
    async function refuse(name: string, everyone: boolean): Promise<HTMLElement> {
      await open([RUBBER, STEEL, NBR, ANNAS, OLD]);
      if (everyone) {
        (el.querySelector('mat-slide-toggle button') as HTMLButtonElement).click();
        await settle();
      }
      button(el, 'New material').click();
      await settle();
      const dialog = overlay();
      const fill = (name: string, value: string) => {
        const input = dialog.querySelector<HTMLInputElement>(`[name="${name}"]`);
        if (!input) {
          throw new Error(`no field "${name}"`);
        }
        input.value = value;
        input.dispatchEvent(new Event('input'));
      };
      fill('name', name);
      fill('density_kg_m3', '1800');
      fill('youngs_modulus_mpa', '10');
      fill('poissons_ratio', '0.49');
      await settle();
      button(dialog, 'Save').click();
      (await sent(URL)).flush(NAME_TAKEN, { status: 409, statusText: 'Conflict' });
      await settle();
      return dialog;
    }

    for (const everyone of [false, true]) {
      it(`REQ-OW-038: "Discard and show it" with the switch ${everyone ? 'on' : 'off'} leaves it on and the row focused and marked`, async () => {
        const dialog = await refuse('fkm 80', everyone);
        button(dialog, 'Discard and show it').click();
        await settle();
        expect(overlay().querySelector('mat-dialog-container')).toBeNull();
        expect(toggle().getAttribute('aria-checked')).toBe('true');
        const shown = row(ANNAS.name);
        expect(shown.getAttribute('aria-current')).toBe('true');
        expect(document.activeElement).toBe(shown);
        expect(el.querySelectorAll('tbody tr[aria-current]').length).toBe(1);
        // Nothing was saved and nothing is read again: http.verify() finds no request.
      });
    }

    it('REQ-OW-038: the mark goes when the switch changes', async () => {
      button(await refuse('FKM 80', true), 'Discard and show it').click();
      await settle();
      toggle().click();
      await settle();
      toggle().click();
      await settle();
      expect(row(ANNAS.name).hasAttribute('aria-current')).toBe(false);
    });

    it('REQ-OW-038: the mark goes when another action of the library starts', async () => {
      button(await refuse('FKM 80', true), 'Discard and show it').click();
      await settle();
      expect(row(ANNAS.name).getAttribute('aria-current')).toBe('true');
      button(el, 'New material').click();
      await settle();
      expect(row(ANNAS.name).hasAttribute('aria-current')).toBe(false);
      button(overlay(), 'Cancel').click();
      await settle();
    });

    it('REQ-OW-038: the mark goes when "Edit" starts', async () => {
      button(await refuse('FKM 80', true), 'Discard and show it').click();
      await settle();
      expect(row(ANNAS.name).getAttribute('aria-current')).toBe('true');
      button(row(NBR.name), `Edit ${NBR.name}`).click();
      await settle();
      expect(row(ANNAS.name).hasAttribute('aria-current')).toBe(false);
      button(overlay(), 'Cancel').click();
      await settle();
    });

    it('REQ-OW-038: the mark goes when "Copy" starts', async () => {
      button(await refuse('FKM 80', true), 'Discard and show it').click();
      await settle();
      expect(row(ANNAS.name).getAttribute('aria-current')).toBe('true');
      button(row(ANNAS.name), `Copy ${ANNAS.name}`).click();
      const request = await sent(`${URL}/${ANNAS.material_id}/copy`);
      request.flush({ ...NBR, material_id: 'x', name: 'FKM 80 copy' });
      (await sent(URL)).flush([RUBBER, STEEL, NBR, ANNAS, OLD]);
      await settle();
      expect(row(ANNAS.name).hasAttribute('aria-current')).toBe(false);
    });

    it('REQ-OW-038: the mark goes when "Delete" starts, also when it is not confirmed', async () => {
      button(await refuse('FKM 80', true), 'Discard and show it').click();
      await settle();
      expect(row(ANNAS.name).getAttribute('aria-current')).toBe('true');
      button(row(NBR.name), `Delete ${NBR.name}`).click();
      await settle();
      button(overlay(), 'Cancel').click();
      await settle();
      expect(row(ANNAS.name).hasAttribute('aria-current')).toBe(false);
    });

    it('REQ-OW-038: no such action for a name that is not of a colleague', async () => {
      const dialog = await refuse(NBR.name, false);
      expect(() => button(dialog, 'Discard and show it')).toThrow();
      button(dialog, 'Cancel').click();
      await settle();
    });

    it('REQ-OW-037: with the switch off, the dialog names the owner of the hidden material', async () => {
      const message = await create('FKM 80', false);
      expect(message).toContain('used by a material of Anna Example');
      expect(message).toContain("Show everyone's");
    });

    it('REQ-OW-037: with the switch on, the dialog names the owner without the switch', async () => {
      expect(await create('FKM 80', true)).toBe(
        'This name is used by a material of Anna Example. Choose a different name.',
      );
    });

    for (const taken of [NBR, STEEL, OLD]) {
      it(`REQ-OW-037: "${taken.name}" is not of a colleague, so the API message stays`, async () => {
        expect(await create(taken.name, false)).toBe(NAME_TAKEN.detail);
      });
    }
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

  describe('transfer of ownership (spec 013)', () => {
    const EMRES: ApiSchemas['MaterialView'] = {
      ...ANNAS,
      material_id: 'cccccccc-0000-4000-8000-000000000005',
      name: 'HNBR 75',
      owner_display_name: EMRE.display_name,
      owner_is_active: false,
    };
    const ALL = [STEEL, NBR, ANNAS, OLD, EMRES];

    /** The session says that the signed-in account is an administrator (REQ-AD-008). */
    async function asAdministrator() {
      const loaded = TestBed.inject(AuthService).loadSession();
      http.expectOne('/api/v1/auth/session').flush(CARLAS_SESSION);
      await loaded;
    }

    async function openAll() {
      await open(ALL);
      (el.querySelector('mat-slide-toggle button') as HTMLButtonElement).click();
      await settle();
    }

    function moreActions(name: string): HTMLButtonElement | null {
      return row(name).querySelector<HTMLButtonElement>(
        `button[aria-label="More actions for ${name}"]`,
      );
    }

    it('REQ-AD-086: "Transfer ownership…" is offered only to an administrator and only for a material whose owner is deactivated or missing', async () => {
      await asAdministrator();
      await openAll();
      for (const name of ['HNBR 75', 'Old silicone']) {
        moreActions(name)!.click();
        await settle();
        expect(
          [...overlay().querySelectorAll('[role="menuitem"]')].map((item) => text(item)),
        ).toEqual(['Transfer ownership…']);
        overlay().querySelector<HTMLElement>('.cdk-overlay-backdrop')!.click();
        await settle();
      }
      // Active owners (REQ-AD-036), and a predefined material never has an owner (REQ-OW-043).
      for (const name of ['NBR 70', 'FKM 80', 'Steel']) {
        expect(moreActions(name)).toBeNull();
      }
    });

    it('REQ-AD-086: a user without the role is not offered the transfer', async () => {
      await openAll();
      expect(el.querySelectorAll('tbody tr').length).toBe(5);
      expect(el.querySelector('button[aria-label^="More actions"]')).toBeNull();
    });

    it('REQ-AD-086: the entry opens the transfer for that one material and the list is read again', async () => {
      await asAdministrator();
      await openAll();
      moreActions('Old silicone')!.click();
      await settle();
      overlay().querySelector<HTMLElement>('[role="menuitem"]')!.click();
      (await sent('/api/v1/admin/accounts')).flush([ANNA, CARLA, EMRE]);
      await settle();

      const dialog = overlay().querySelector('mat-dialog-container') as HTMLElement;
      expect(text(dialog)).toContain('Material "Old silicone"');
      expect(dialog.querySelector('mat-radio-group')).toBeNull();
      dialog.querySelector<HTMLElement>('mat-select')!.click();
      await settle();
      overlay().querySelector<HTMLElement>('mat-option')!.click();
      await settle();

      const selection = {
        source: { kind: 'item', item_kind: 'material', item_id: OLD.material_id },
        only: null,
        to_account_id: ANNA.account_id,
      };
      button(dialog, 'Continue').click();
      const preview = await sent('/api/v1/admin/ownership/transfers/preview');
      expect(preview.request.body).toEqual(selection);
      preview.flush({ setups: 0, materials: 1 });
      await settle();
      expect(text(dialog.querySelector('[role="status"]')!)).toBe(
        '0 setups and 1 material will get the owner Anna Example.',
      );

      button(dialog, 'Transfer').click();
      const transfer = await sent('/api/v1/admin/ownership/transfers');
      expect(transfer.request.body).toEqual(selection);
      transfer.flush({ setups: 0, materials: 1 });
      (await sent(URL)).flush([
        STEEL,
        NBR,
        ANNAS,
        { ...OLD, owner_display_name: ANNA.display_name, owner_is_active: true },
        EMRES,
      ]);
      await settle();
      expect(text(dialog.querySelector('[role="status"]')!)).toBe(
        'Transferred 0 setups and 1 material.',
      );
      button(dialog, 'Close').click();
      await settle();

      expect(text(row('Old silicone'))).toContain('Anna Example');
      expect(moreActions('Old silicone')).toBeNull();
      expect(document.activeElement).toBe(el.querySelector('h1'));
    });
  });
});
