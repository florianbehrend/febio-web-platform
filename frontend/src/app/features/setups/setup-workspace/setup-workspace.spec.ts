import { ChangeDetectionStrategy, Component, input, output } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { MATERIAL_ANIMATIONS } from '@angular/material/core';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { Router, provideRouter } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import type { ApiSchemas } from '../../../core/api/api-client';
import { AuthService } from '../../../core/auth/auth.service';
import {
  ANNA,
  CARLA,
  CARLAS_SESSION,
  EMRE,
} from '../../administration/testing/administration-fixtures';
import { ModelViewer } from '../model-viewer/model-viewer';
import { SetupStore } from '../setup.store';
import { NBR } from '../../materials/testing/material-fixtures';
import {
  PARTS,
  SETUP_ID,
  STALE_PROBLEM,
  emptySetup,
  othersSetup,
  pendingImport,
  readySetup,
} from '../testing/setup-fixtures';
import { SetupWorkspace } from './setup-workspace';

const URL = `/api/v1/setups/${SETUP_ID}`;
const HISTORY: ApiSchemas['HistoryPage'] = {
  entries: [
    {
      version: 8,
      kind: 'changed',
      source: 'request',
      changed_by: 'Bert Example',
      changed_by_deactivated: false,
      changed_by_me: false,
      changed_at: '2026-12-03T14:02:00Z',
      changes: [{ field: 'setup.name', subject: {}, old: 'Seal A', new: 'Seal B', unit: null }],
    },
  ],
  next_cursor: null,
};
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
// meshPreviewKey is bound so regenerate/delete reloads the mesh GLB (REQ-ME-040).
@Component({
  selector: 'app-model-viewer',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: '',
})
class ViewerStub {
  readonly geometryId = input<string | null>(null);
  readonly setupId = input<string | null>(null);
  readonly meshPreviewKey = input<string | null>(null);
  readonly previewMode = input<'geometry' | 'mesh'>('geometry');
  readonly hiddenBodyIds = input<readonly string[]>([]);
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
    // A dialog or menu a test left open must not reach the next test.
    document.querySelector('.cdk-overlay-container')?.replaceChildren();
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

  it('REQ-ME-040: meshPreviewKey follows generated_at so regenerate/delete reloads the preview', async () => {
    const generatedAt = '2026-12-18T12:00:00Z';
    await open(
      'mesh',
      readySetup({
        mesh: {
          state: 'ready',
          kind: 'sector',
          generated_at: generatedAt,
          preview_available: true,
          may_change: true,
          parts: [],
        },
      }),
    );
    const viewer = harness.fixture.debugElement.query(
      (node) => node.componentInstance instanceof ViewerStub,
    );
    expect(viewer?.componentInstance.meshPreviewKey()).toBe(generatedAt);
  });

  it('REQ-ME-040: the preview key follows generated_at only, not the mesh state', async () => {
    const generatedAt = '2026-12-18T12:00:00Z';
    const mesh = (state: string, generated_at?: string) =>
      readySetup({
        mesh: { state, generated_at, preview_available: true, may_change: true, parts: [] },
      });
    await open('mesh', mesh('ready', generatedAt));
    const key = () =>
      (
        harness.fixture.debugElement.query((node) => node.componentInstance instanceof ViewerStub)
          .componentInstance as ViewerStub
      ).meshPreviewKey();
    expect(key()).toBe(generatedAt);

    // Out of date is the same mesh: same key, so no reload and no camera reset.
    harness.fixture.debugElement
      .query((node) => node.componentInstance instanceof SetupWorkspace)
      .injector.get(SetupStore)
      .refresh();
    (await sent(URL)).flush(mesh('out_of_date', generatedAt));
    await settle();
    expect(key()).toBe(generatedAt);
  });

  it('REQ-ME-040: without generated_at the preview key is not the mesh state', async () => {
    await open(
      'mesh',
      readySetup({
        mesh: { state: 'generating', preview_available: false, may_change: true, parts: [] },
      }),
    );
    const viewer = harness.fixture.debugElement.query(
      (node) => node.componentInstance instanceof ViewerStub,
    );
    expect(viewer.componentInstance.meshPreviewKey()).toBeNull();
    http.match(URL).forEach((poll) => poll.flush(readySetup()));
  });

  it('REQ-ME-040, REQ-ME-042: the mesh view and hidden parts apply only on the Mesh step', async () => {
    await open(
      'mesh',
      readySetup({
        mesh: { state: 'ready', preview_available: true, may_change: true, parts: [] },
      }),
    );
    const viewer = () =>
      harness.fixture.debugElement.query((node) => node.componentInstance instanceof ViewerStub)
        .componentInstance as ViewerStub;
    const store = harness.fixture.debugElement
      .query((node) => node.componentInstance instanceof SetupWorkspace)
      .injector.get(SetupStore);
    store.setPreviewMode('mesh');
    store.togglePartVisibility(PARTS[0].body_id);
    harness.detectChanges();
    expect([viewer().previewMode(), viewer().hiddenBodyIds()]).toEqual([
      'mesh',
      [PARTS[0].body_id],
    ]);

    await harness.navigateByUrl(`/setups/${SETUP_ID}/loads`, SetupWorkspace);
    await settle();
    expect([viewer().previewMode(), viewer().hiddenBodyIds()]).toEqual(['geometry', []]);

    await harness.navigateByUrl(`/setups/${SETUP_ID}/mesh`, SetupWorkspace);
    await settle();
    expect([viewer().previewMode(), viewer().hiddenBodyIds()]).toEqual([
      'mesh',
      [PARTS[0].body_id],
    ]);
  });

  it('REQ-ME-041: a part selected in the list is highlighted in the mesh view, and a pick there selects it in the list', async () => {
    await open(
      'mesh',
      readySetup({
        mesh: { state: 'ready', preview_available: true, may_change: true, parts: [] },
      }),
    );
    const viewer = () =>
      harness.fixture.debugElement.query((node) => node.componentInstance instanceof ViewerStub)
        .componentInstance as ViewerStub;
    harness.fixture.debugElement
      .query((node) => node.componentInstance instanceof SetupWorkspace)
      .injector.get(SetupStore)
      .setPreviewMode('mesh');
    harness.detectChanges();
    expect(viewer().previewMode()).toBe('mesh');

    el.querySelectorAll<HTMLElement>('[role="option"]')[1].click();
    await settle();
    expect(viewer().selectedBodyId()).toBe(PARTS[1].body_id);

    viewer().bodyPicked.emit(PARTS[2].body_id);
    await settle();
    expect(selectedRow()).toBe(PARTS[2].name);
    expect(viewer().selectedBodyId()).toBe(PARTS[2].body_id);
  });

  it('REQ-ME-043: the mesh view says that the mesh is out of date, also without a reason', async () => {
    await open(
      'mesh',
      readySetup({
        mesh: {
          state: 'out_of_date',
          out_of_date_reason: null,
          preview_available: true,
          may_change: true,
          parts: [],
        },
      }),
    );
    const notice = el.querySelector('.preview-mode [role="status"]');
    expect(text(notice)).toBe('The mesh is out of date.');
  });

  it('REQ-ME-044: a mesh too large for the view says so in words', async () => {
    await open(
      'mesh',
      readySetup({
        mesh: { state: 'out_of_date', preview_available: false, may_change: true, parts: [] },
      }),
    );
    const mode = text(el.querySelector('.preview-mode'));
    expect(mode).toContain('The mesh view is not available for a mesh of this size.');
    expect(mode).not.toContain('REQ-');
  });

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
    const [material] = [
      ...el.querySelectorAll<HTMLAnchorElement>('app-readiness-step [data-findings] a'),
    ];
    expect(text(material)).toContain(NO_MATERIAL.message);

    material.click();
    await settle();
    expect(TestBed.inject(Router).url).toBe(`/setups/${SETUP_ID}/materials`);
    expect(el.querySelector('app-materials-step')).not.toBeNull();
    expect(selectedRow()).toBe('Assembly.3');
    expect(el.querySelector('.steps a[aria-current="step"]')?.textContent).toContain('Materials');
  });

  function footer(): HTMLElement {
    return el.querySelector('nav[aria-label="Previous and next step"]') as HTMLElement;
  }

  /** The text of a control without the names of its icons. */
  function label(node: Element): string {
    const copy = node.cloneNode(true) as Element;
    copy.querySelectorAll('mat-icon').forEach((icon) => icon.remove());
    return text(copy);
  }

  function footerLinks(): [string, string | null][] {
    return [...footer().querySelectorAll('a')].map((a) => [label(a), a.getAttribute('href')]);
  }

  it('REQ-SI-097: every step ends with links to the step before and after it, by name', async () => {
    await open('loads', readySetup());
    expect(footerLinks()).toEqual([
      ['Back: Materials', `/setups/${SETUP_ID}/materials`],
      ['Next: Interactions', `/setups/${SETUP_ID}/interactions`],
    ]);
    // The footer is the last thing in the step panel.
    expect(el.querySelector('.panel')?.lastElementChild).toBe(footer());
  });

  it('REQ-SI-097: the first step has no "Back" and the last step no "Next"', async () => {
    await open('geometry', readySetup());
    expect(footerLinks()).toEqual([['Next: Materials', `/setups/${SETUP_ID}/materials`]]);
    await harness.navigateByUrl(`/setups/${SETUP_ID}/readiness`);
    await settle();
    expect(footerLinks()).toEqual([['Back: Mesh', `/setups/${SETUP_ID}/mesh`]]);
  });

  it('REQ-SI-099: without a geometry "Next" is shown as not available, with the reason', async () => {
    await open('geometry', emptySetup());
    expect(footerLinks()).toEqual([]);
    const next = footer().querySelector('[aria-disabled="true"]') as HTMLElement;
    expect(text(next)).toBe('Next: Materials');
    const reason = document.getElementById(next.getAttribute('aria-describedby') ?? '');
    expect(text(reason)).toBe('Upload a geometry first.');
    // aria-disabled counts only on an element with a role (review of pull request 57).
    expect(next.getAttribute('role')).toBe('link');
  });

  it('REQ-SI-099, REQ-SI-095: steps that are not available yet are announced as unavailable links', async () => {
    await open('geometry', emptySetup());
    const unavailable = [...el.querySelectorAll('nav[aria-label="Steps"] [aria-disabled="true"]')];
    expect(unavailable.map((item) => text(item))).toEqual([
      'Materials',
      'Loads',
      'Interactions',
      'Mesh',
      'Readiness',
    ]);
    expect(unavailable.every((item) => item.getAttribute('role') === 'link')).toBe(true);
  });

  it('REQ-SI-100: a link beside the name of the setup opens the list of setups', async () => {
    await open('mesh', readySetup());
    const crumb = el.querySelector('.head nav[aria-label="Breadcrumb"] a');
    expect([text(crumb), crumb?.getAttribute('href')]).toEqual(['Setups', '/setups']);
  });

  it('REQ-SI-103: "Next" and "Back" move the focus to the heading of the opened step', async () => {
    await open('loads', readySetup());
    (footer().querySelector('a:last-of-type') as HTMLElement).click();
    await settle();
    expect(TestBed.inject(Router).url).toBe(`/setups/${SETUP_ID}/interactions`);
    expect(document.activeElement?.tagName).toBe('H2');
    expect(text(document.activeElement)).toBe('Interactions');

    (footer().querySelector('a') as HTMLElement).click();
    await settle();
    expect(TestBed.inject(Router).url).toBe(`/setups/${SETUP_ID}/loads`);
    expect(text(document.activeElement)).toBe('Loads');
    // The step bar still marks the current step.
    expect(text(el.querySelector('nav[aria-label="Steps"] [aria-current="step"]'))).toBe('Loads');
  });

  it('REQ-SI-103: a step opened in the step bar leaves the focus where it is', async () => {
    await open('loads', readySetup());
    const link = el.querySelector<HTMLElement>('nav[aria-label="Steps"] li:nth-child(5) a');
    link?.focus();
    link?.click();
    await settle();
    expect(TestBed.inject(Router).url).toBe(`/setups/${SETUP_ID}/mesh`);
    expect(document.activeElement).toBe(link);
  });

  it('REQ-SI-103: "Next" opened in a new tab does not move the focus later', async () => {
    await open('loads', readySetup());
    const next = footer().querySelector('a:last-of-type') as HTMLElement;
    next.addEventListener('click', (event) => event.preventDefault()); // no new tab in the test
    next.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, ctrlKey: true }));
    await settle();
    expect(TestBed.inject(Router).url).toBe(`/setups/${SETUP_ID}/loads`);

    // A step opened in the step bar afterwards leaves the focus on its link.
    const link = el.querySelector<HTMLElement>('nav[aria-label="Steps"] li:nth-child(5) a');
    link?.focus();
    link?.click();
    await settle();
    expect(TestBed.inject(Router).url).toBe(`/setups/${SETUP_ID}/mesh`);
    expect(document.activeElement).toBe(link);
  });

  it('REQ-SI-103: a "Next" whose navigation is cancelled does not move the focus later', async () => {
    await open('loads', readySetup());
    const router = TestBed.inject(Router);
    const link = el.querySelector<HTMLElement>('nav[aria-label="Steps"] li:nth-child(5) a');
    link?.focus();
    // "Next" starts a navigation that a second one, as from the step bar, cancels at once.
    (footer().querySelector('a:last-of-type') as HTMLElement).click();
    void router.navigateByUrl(`/setups/${SETUP_ID}/mesh`);
    await settle();
    expect(router.url).toBe(`/setups/${SETUP_ID}/mesh`);
    expect(document.activeElement).toBe(link);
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

    /**
     * Form controls and buttons of the open step that are still usable. `mat-select` is not a
     * native control, so a disabled fieldset does not disable it: it must say so itself.
     */
    function usable(): string[] {
      const step = el.querySelector('.panel > :first-child') as HTMLElement;
      return [...step.querySelectorAll<HTMLElement>('input, select, textarea, button, mat-select')]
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

  it('REQ-GR-074: the header says who changed the setup last', async () => {
    await open('geometry', readySetup({ last_changed_by: 'Bert Example' }));
    expect(text(el.querySelector('header'))).toMatch(/Last changed by Bert Example, .*\d\d:\d\d/);
  });

  it('REQ-GR-074: the header says so when the last change is not known', async () => {
    await open('geometry', readySetup({ last_changed_by: null }));
    expect(text(el.querySelector('header'))).toContain('Last changed: unknown');
  });

  describe('a setup that was changed in the meantime (REQ-GR-075)', () => {
    const REFUSED = { status: 412, statusText: 'Precondition Failed' };
    const banner = (root: ParentNode = el) =>
      root.querySelector<HTMLElement>('app-stale-version-banner [role="alert"]');
    const sizeField = () => el.querySelector('app-mesh-step input') as HTMLInputElement;
    const overlay = () => document.querySelector('.cdk-overlay-container') as HTMLElement;

    async function refuseMeshSize() {
      await open('mesh', readySetup({ version: 7 }));
      sizeField().value = '0.33';
      sizeField().dispatchEvent(new Event('blur'));
      (await sent(`${URL}/parts/${PARTS[0].part_id}`)).flush(STALE_PROBLEM, REFUSED);
      await settle();
    }

    it('REQ-GR-075: the banner takes the focus and the typed value stays', async () => {
      await refuseMeshSize();
      expect(text(banner())).toContain('Bert Example changed this setup');
      expect(document.activeElement).toBe(banner());
      expect(sizeField().value).toBe('0.33');
    });

    it('REQ-GR-075: the reload discards the typed value and moves the focus to the step', async () => {
      await refuseMeshSize();
      banner()?.querySelector('button')?.click();
      // The size of the part is the same as before, so only a new step can show it again.
      (await sent(URL)).flush(readySetup({ version: 8 }));
      await settle();
      expect(banner()).toBeNull();
      expect(sizeField().value).toBe(String(PARTS[0].max_mesh_size_mm));
      expect(document.activeElement).toBe(el.querySelector('.panel h2'));
    });

    it('REQ-GR-075: a reload that fails says so and keeps the typed value', async () => {
      await refuseMeshSize();
      banner()?.querySelector('button')?.click();
      (await sent(URL)).flush({}, { status: 503, statusText: 'Service Unavailable' });
      await settle();
      expect(text(banner())).toContain('The setup could not be loaded.');
      expect(sizeField().value).toBe('0.33');
    });

    it('REQ-GR-075: a refused rename is explained in its dialog, then in the workspace', async () => {
      await open('geometry', readySetup({ version: 7 }));
      el.querySelector<HTMLButtonElement>('[aria-label="Rename setup"]')?.click();
      await settle();
      overlay().querySelector<HTMLButtonElement>('button[type="submit"]')?.click();
      (await sent(URL)).flush(STALE_PROBLEM, REFUSED);
      await settle();
      expect(document.activeElement).toBe(banner(overlay()));
      expect(banner()).toBeNull();

      const cancel = [...overlay().querySelectorAll('button')].find((b) => text(b) === 'Cancel');
      cancel?.click();
      await settle();
      expect(text(banner())).toContain('Bert Example changed this setup');
    });

    it('REQ-CH-074: the changes since the held version open over the typed value', async () => {
      await refuseMeshSize();
      const show = [...banner()!.querySelectorAll('button')].find(
        (b) => text(b) === 'Show what changed',
      );
      show!.click();
      (await sent(`${URL}/history?after_version=7`)).flush(HISTORY);
      await settle();
      expect(text(overlay().querySelector('h2'))).toBe('Changes since you opened this setup');
      expect(text(overlay().querySelector('li'))).toContain('Name: Seal A → Seal B');
      expect(sizeField().value).toBe('0.33');
    });

    it('REQ-CH-074: a refused rename shows them over its dialog', async () => {
      await open('geometry', readySetup({ version: 7 }));
      el.querySelector<HTMLButtonElement>('[aria-label="Rename setup"]')?.click();
      await settle();
      overlay().querySelector<HTMLButtonElement>('button[type="submit"]')?.click();
      (await sent(URL)).flush(STALE_PROBLEM, REFUSED);
      await settle();
      [...overlay().querySelectorAll('button')]
        .find((b) => text(b) === 'Show what changed')!
        .click();
      (await sent(`${URL}/history?after_version=7`)).flush(HISTORY);
      await settle();
      expect(overlay().querySelectorAll('mat-dialog-container').length).toBe(2);
    });
  });

  for (const [name, find] of [
    ['the action', (b: Element) => /History$/.test(b.textContent!.trim())],
    ['"last changed by"', (b: Element) => !!b.closest('app-last-changed')],
  ] as const) {
    it(`REQ-CH-070: ${name} opens the history, also in a setup of someone else`, async () => {
      await open('geometry', othersSetup());
      [...el.querySelectorAll<HTMLButtonElement>('header button')].find(find)!.click();
      (await sent(`${URL}/history`)).flush(HISTORY);
      await settle();
      const panel = document.querySelector('app-history-panel')!;
      expect(text(panel.querySelector('h2'))).toBe('History of O-ring seal');
      expect(panel.querySelectorAll('li').length).toBe(1);
    });
  }

  describe('transfer of ownership (spec 013)', () => {
    const EMRES = othersSetup({ owner_display_name: EMRE.display_name, owner_is_active: false });

    async function asAdministrator() {
      const loaded = TestBed.inject(AuthService).loadSession();
      http.expectOne('/api/v1/auth/session').flush(CARLAS_SESSION);
      await loaded;
    }

    function moreActions(): HTMLButtonElement | null {
      return el.querySelector<HTMLButtonElement>('.head button[aria-label="More actions"]');
    }

    function overlay(): HTMLElement {
      return document.querySelector('.cdk-overlay-container') as HTMLElement;
    }

    it('REQ-AD-086: "Transfer ownership…" is offered only to an administrator and only for a setup whose owner is deactivated or missing', async () => {
      await open('geometry', EMRES);
      expect(moreActions()).toBeNull(); // not an administrator

      await asAdministrator();
      harness.detectChanges();
      expect(moreActions()).not.toBeNull();
    });

    it('REQ-AD-086: a setup without an owner offers the transfer to an administrator', async () => {
      await asAdministrator();
      await open('loads', othersSetup({ owner_display_name: null, owner_is_active: null }));
      expect(moreActions()).not.toBeNull();
    });

    it('REQ-AD-036: a setup of an active owner does not offer the transfer', async () => {
      await asAdministrator();
      await open('geometry', othersSetup());
      expect(moreActions()).toBeNull();
    });

    it('REQ-AD-086: the entry transfers this setup and reads it again', async () => {
      await asAdministrator();
      await open('geometry', EMRES);
      moreActions()!.click();
      await settle();
      const item = overlay().querySelector<HTMLElement>('[role="menuitem"]')!;
      expect(text(item)).toBe('Transfer ownership…');
      item.click();
      (await sent('/api/v1/admin/accounts')).flush([ANNA, CARLA, EMRE]);
      await settle();

      const dialog = overlay().querySelector('mat-dialog-container') as HTMLElement;
      expect(text(dialog)).toContain('Setup "O-ring seal"');
      const press = (label: string) =>
        [...dialog.querySelectorAll('button')].find((button) => text(button) === label)!.click();
      dialog.querySelector<HTMLElement>('mat-select')!.click();
      await settle();
      overlay().querySelector<HTMLElement>('mat-option')!.click();
      await settle();
      press('Continue');
      const preview = await sent('/api/v1/admin/ownership/transfers/preview');
      expect(preview.request.body).toEqual({
        source: { kind: 'item', item_kind: 'setup', item_id: SETUP_ID },
        only: null,
        to_account_id: ANNA.account_id,
      });
      preview.flush({ setups: 1, materials: 0 });
      await settle();
      press('Transfer');
      (await sent('/api/v1/admin/ownership/transfers')).flush({ setups: 1, materials: 0 });
      (await sent(URL)).flush(
        othersSetup({ owner_display_name: ANNA.display_name, owner_is_active: true }),
      );
      await settle();
      expect(text(dialog.querySelector('[role="status"]'))).toBe(
        'Transferred 1 setup and 0 materials.',
      );
      press('Close');
      await settle();

      expect(text(el.querySelector('[data-read-only]'))).toContain(
        'This setup belongs to Anna Example.',
      );
      expect(moreActions()).toBeNull();
      expect(document.activeElement).toBe(el.querySelector('h1'));
    });
  });
});
