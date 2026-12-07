import { ChangeDetectionStrategy, Component, input, output } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { MATERIAL_ANIMATIONS } from '@angular/material/core';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { Router, provideRouter } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import type { ApiSchemas } from '../../../core/api/api-client';
import { ModelViewer } from '../model-viewer/model-viewer';
import { NBR } from '../../materials/testing/material-fixtures';
import {
  PARTS,
  SETUP_ID,
  emptySetup,
  othersSetup,
  pendingImport,
  readySetup,
} from '../testing/setup-fixtures';
import { SetupWorkspace } from './setup-workspace';

const URL = `/api/v1/setups/${SETUP_ID}`;
type Finding = ApiSchemas['Finding'];
type Setup = ApiSchemas['SetupDetail'];

const NO_MATERIAL: Finding = {
  code: 'material_missing',
  severity: 'blocking',
  message: 'Assembly.3 has no material.',
  step: 'materials',
  part_id: PARTS[2].part_id,
};
const NO_FIXATION: Finding = {
  code: 'fixation_missing',
  severity: 'blocking',
  message: 'No part is fixed. Fix at least one part in at least one direction.',
  step: 'loads',
  part_id: null,
};
const NO_CONTACTS: Finding = {
  code: 'contacts_missing',
  severity: 'warning',
  message: 'No contact is defined.',
  step: 'interactions',
  part_id: null,
};
const NOT_READY = { ready: false, findings: [NO_MATERIAL, NO_FIXATION, NO_CONTACTS] };

/** Stands in for the 3D preview, which needs WebGL. */
@Component({
  selector: 'app-model-viewer',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: '',
})
class ViewerStub {
  readonly geometryId = input<string | null>(null);
  readonly parts = input<unknown[]>([]);
  readonly selectedBodyId = input<string | null>(null);
  readonly bodyPicked = output<string | null>();
}

describe('SetupWorkspace', () => {
  let harness: RouterTestingHarness;
  let http: HttpTestingController;
  let el: HTMLElement;

  beforeEach(async () => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        { provide: MATERIAL_ANIMATIONS, useValue: { animationsDisabled: true } },
        provideRouter([{ path: 'setups/:setupId/:step', component: SetupWorkspace }]),
      ],
    });
    TestBed.overrideComponent(SetupWorkspace, {
      remove: { imports: [ModelViewer] },
      add: { imports: [ViewerStub] },
    });
    http = TestBed.inject(HttpTestingController);
    harness = await RouterTestingHarness.create();
  });

  afterEach(() => {
    // The Materials step reads the library; nothing in these tests depends on it.
    http.match('/api/v1/materials').forEach((request) => request.flush([]));
    http.verify();
  });

  async function open(step: string, setup: Setup) {
    const opened = harness.navigateByUrl(`/setups/${SETUP_ID}/${step}`, SetupWorkspace);
    (await sent(URL)).flush(setup);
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

  function text(node: Element | null): string {
    return (node?.textContent ?? '').replace(/\s+/g, ' ').trim();
  }

  function chip(): HTMLAnchorElement | null {
    return el.querySelector<HTMLAnchorElement>('a.chip');
  }

  function selectedRow(): string {
    return text(el.querySelector('[role="option"][aria-selected="true"] .part-name'));
  }

  it('REQ-SI-086: the chip counts what is left to fix and leads to the Readiness step', async () => {
    await open('geometry', readySetup({ readiness: NOT_READY }));
    expect(text(chip())).toContain('2 to fix'); // the warning is not counted
    expect(chip()?.getAttribute('href')).toBe(`/setups/${SETUP_ID}/readiness`);

    chip()?.click();
    await settle();
    expect(TestBed.inject(Router).url).toBe(`/setups/${SETUP_ID}/readiness`);
    expect(text(el.querySelector('app-readiness-step [data-verdict]'))).toContain('2 to fix');
  });

  it('REQ-SI-086: the chip changes when a saved change has made the setup ready', async () => {
    const setup = readySetup({ readiness: { ready: false, findings: [NO_FIXATION] } });
    await open('mesh', setup);
    expect(text(chip())).toContain('1 to fix');

    const field = el.querySelector('app-mesh-step input') as HTMLInputElement;
    field.value = '0.5';
    field.dispatchEvent(new Event('blur'));
    (await sent(`${URL}/parts/${PARTS[0].part_id}`)).flush({ ...PARTS[0], max_mesh_size_mm: 0.5 });
    // Every save ends with a read of the setup, which carries the new report.
    (await sent(URL)).flush(
      readySetup({
        parts: [{ ...PARTS[0], max_mesh_size_mm: 0.5 }, PARTS[1], PARTS[2]],
        readiness: { ready: true, findings: [] },
      }),
    );
    await settle();
    expect(text(chip())).toContain('Ready');
    expect(chip()?.classList.contains('ready')).toBe(true);
  });

  it('REQ-SI-086: no chip while there is no geometry; the later steps are not offered', async () => {
    await open('geometry', emptySetup());
    expect(chip()).toBeNull();
    const steps = [...el.querySelectorAll('.steps li')];
    expect(steps.map((li) => text(li))).toEqual([
      'Geometry',
      'Materials',
      'Loads',
      'Interactions',
      'Mesh',
      'Readiness',
    ]);
    expect(steps.map((li) => li.querySelector('a') !== null)).toEqual([
      true,
      false,
      false,
      false,
      false,
      false,
    ]);
  });

  it('REQ-SI-087: a finding opens its step and selects its part in the part list', async () => {
    await open('readiness', readySetup({ readiness: NOT_READY }));
    const [material] = [...el.querySelectorAll<HTMLAnchorElement>('app-readiness-step a')];
    expect(text(material)).toContain(NO_MATERIAL.message);

    material.click();
    await settle();
    expect(TestBed.inject(Router).url).toBe(`/setups/${SETUP_ID}/materials`);
    expect(el.querySelector('app-materials-step')).not.toBeNull();
    expect(selectedRow()).toBe('Assembly.3');
    expect(el.querySelector('.steps a[aria-current="step"]')?.textContent).toContain('Materials');
  });

  it('REQ-SI-093: the Mesh and Readiness steps have their own screens', async () => {
    await open('mesh', readySetup());
    expect(el.querySelector('app-mesh-step')).not.toBeNull();
    expect(el.querySelectorAll('app-mesh-step input').length).toBe(3);

    await harness.navigateByUrl(`/setups/${SETUP_ID}/readiness`);
    await settle();
    expect(el.querySelector('app-mesh-step')).toBeNull();
    expect(text(el.querySelector('app-readiness-step [data-verdict]'))).toContain(
      'Ready for simulation',
    );
  });

  describe('ownership (spec 006)', () => {
    /** Anna's setup as Bert sees it, with an input of every kind, so every control is shown. */
    function annasSetup(overrides: Partial<Setup> = {}): Setup {
      return othersSetup({
        geometry_import: pendingImport('failed', 'The file is not a STEP file.'),
        parts: [
          {
            ...PARTS[0],
            material: {
              name: NBR.name,
              model: NBR.model,
              density_kg_m3: NBR.density_kg_m3,
              parameters: NBR.parameters,
              estimated_from_shore_a: NBR.estimated_from_shore_a,
              source_material_id: NBR.material_id,
              library_state: 'changed',
            },
            fixation: { x: true, y: true, z: true },
          },
          { ...PARTS[1], movement: { dx_mm: 0, dy_mm: -4, dz_mm: 0 } },
          { ...PARTS[2], force: { fx_n: 0, fy_n: -1, fz_n: 0 } },
        ],
        contacts: [
          {
            contact_id: 'cccccccc-0000-4000-8000-000000000001',
            part_a_id: PARTS[0].part_id,
            part_b_id: PARTS[1].part_id,
            friction_coefficient: 0.05,
            warnings: [],
          },
        ],
        ...overrides,
      });
    }

    function banner(): HTMLElement | null {
      return el.querySelector<HTMLElement>('[data-read-only]');
    }

    /** Form controls and buttons of the open step that are still usable. */
    function usable(): string[] {
      const step = el.querySelector('.panel > :first-child') as HTMLElement;
      return [...step.querySelectorAll<HTMLElement>('input, select, textarea, button')]
        .filter(
          // A control in a disabled fieldset matches :disabled without its own attribute.
          (control) =>
            !control.matches(':disabled') && control.getAttribute('aria-disabled') !== 'true',
        )
        .map((control) => control.getAttribute('aria-label') ?? text(control));
    }

    it('REQ-OW-033: the banner names the owner and offers to duplicate', async () => {
      await open('geometry', annasSetup());
      expect(text(banner())).toContain('This setup belongs to Anna Example.');
      expect(text(banner())).toContain('You can look at everything. To change it, duplicate it.');
      expect(el.querySelector('button[aria-label="Rename setup"]')).toBeNull();
    });

    it('REQ-OW-033: a setup without an owner says so', async () => {
      await open('geometry', annasSetup({ owner_display_name: null }));
      expect(text(banner())).toContain('This setup has no owner.');
    });

    it('REQ-OW-033: no banner on a setup the user may change', async () => {
      await open('geometry', readySetup());
      expect(banner()).toBeNull();
      expect(el.querySelector('button[aria-label="Rename setup"]')).not.toBeNull();
    });

    it('REQ-OW-033: Duplicate in the banner makes a copy and opens it', async () => {
      const copyId = '44444444-4444-4444-8444-444444444444';
      await open('loads', annasSetup());
      (banner()?.querySelector('button') as HTMLButtonElement).click();
      const request = await sent(`${URL}/duplicate`);
      expect([request.request.method, request.request.body]).toEqual(['POST', {}]);
      request.flush(readySetup({ setup_id: copyId, name: 'O-ring seal copy' }));
      (await sent(`/api/v1/setups/${copyId}`)).flush(
        readySetup({ setup_id: copyId, name: 'O-ring seal copy' }),
      );
      await settle();
      expect(TestBed.inject(Router).url).toBe(`/setups/${copyId}/geometry`);
      expect(banner()).toBeNull();
    });

    it('REQ-OW-033: a refused duplication is explained in the banner', async () => {
      await open('geometry', annasSetup());
      (banner()?.querySelector('button') as HTMLButtonElement).click();
      (await sent(`${URL}/duplicate`)).flush(
        { status: 409, detail: 'The geometry of this setup is still being processed.' },
        { status: 409, statusText: 'Conflict' },
      );
      await settle();
      expect(text(banner()?.querySelector('[role="alert"]') ?? null)).toContain(
        'still being processed',
      );
      expect(TestBed.inject(Router).url).toBe(`/setups/${SETUP_ID}/geometry`);
    });

    for (const step of ['geometry', 'materials', 'loads', 'interactions', 'mesh']) {
      it(`REQ-OW-033: no input of the ${step} step can be changed`, async () => {
        await open(step, annasSetup());
        if (step === 'materials') {
          http.match('/api/v1/materials').forEach((request) => request.flush([NBR]));
          await settle();
        }
        expect(usable()).toEqual([]);
        // Navigation and part selection keep working.
        const row = el.querySelectorAll<HTMLElement>('[role="option"]')[1];
        row.click();
        await settle();
        expect(row.getAttribute('aria-selected')).toBe('true');
      });
    }

    it('REQ-OW-033: the actions that change are hidden, not only disabled', async () => {
      for (const step of ['geometry', 'materials', 'loads', 'interactions']) {
        await harness.navigateByUrl(`/setups/${SETUP_ID}/${step}`);
        if (step === 'geometry') {
          (await sent(URL)).flush(annasSetup());
        }
        await settle();
        el = harness.routeNativeElement as HTMLElement;
        const labels = [...el.querySelectorAll('.panel button')].map(
          (b) => b.getAttribute('aria-label') ?? text(b),
        );
        expect(
          labels.filter((l) => /Choose|Replace|Upload|Dismiss|Remove|Update|Delete|Add/.test(l)),
        ).toEqual([]);
      }
    });
  });
});
