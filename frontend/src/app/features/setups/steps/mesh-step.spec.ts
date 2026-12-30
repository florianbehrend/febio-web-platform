import { DatePipe } from '@angular/common';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { MATERIAL_ANIMATIONS } from '@angular/material/core';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { provideRouter } from '@angular/router';
import type { ApiSchemas } from '../../../core/api/api-client';
import { POLL_INTERVAL_MS, SetupStore } from '../setup.store';
import { PARTS, SETUP_ID, othersSetup, readySetup } from '../testing/setup-fixtures';
import { MeshStep, formatDuration, formatElapsed, formatLimit } from './mesh-step';

const URL = `/api/v1/setups/${SETUP_ID}`;
type Part = ApiSchemas['PartView'];

/** Housing, seating and O-ring with the sizes and defaults of the reference case. */
const HOUSING: Part = { ...PARTS[0], name: 'Housing', max_mesh_size_mm: 0.45 };
const SEATING: Part = {
  ...PARTS[1],
  name: 'Seating',
  dimensions_mm: { x: 17.29, y: 4, z: 17.29 },
  max_mesh_size_mm: 0.4,
};
const RING: Part = {
  ...PARTS[2],
  name: 'O-Ring',
  dimensions_mm: { x: 17.9, y: 1.5, z: 17.9 },
  max_mesh_size_mm: 0.15,
};
const ALL = [HOUSING, SEATING, RING];
const partUrl = (part: Part) => `${URL}/parts/${part.part_id}`;

describe('formatLimit', () => {
  it('REQ-SI-072: the stated limit is never above the real limit', () => {
    const cases: [number, string][] = [
      [17.9, '17.9'],
      [21.84, '21.84'],
      [4, '4'],
      // Never rounded up: the stated value must itself be accepted.
      [12.3456789, '12.3456'],
      [0.99999, '0.9999'],
      [1234.56789, '1234.5678'],
      // Smaller than the last shown digit: stated in full rather than as 0.
      [0.00004, '0.00004'],
    ];
    for (const [extent, shown] of cases) {
      expect(formatLimit(extent)).toBe(shown);
      expect(Number(formatLimit(extent))).toBeLessThanOrEqual(extent);
    }
  });
});

describe('formatElapsed', () => {
  it('REQ-ME-064: the time since the start is shown in seconds, then minutes', () => {
    expect(formatElapsed(-500)).toBe('0 s');
    expect(formatElapsed(42_400)).toBe('42 s');
    expect(formatElapsed(60_000)).toBe('1 min 0 s');
    expect(formatElapsed(185_000)).toBe('3 min 5 s');
  });

  it('REQ-ME-030: the generation time is shown in ms, s with one decimal, then minutes', () => {
    expect(formatDuration(850)).toBe('850 ms');
    expect(formatDuration(999.4)).toBe('999 ms');
    expect(formatDuration(999.5)).toBe('1 s'); // not "1000 ms"
    expect(formatDuration(4200)).toBe('4.2 s');
    expect(formatDuration(59_940)).toBe('59.9 s');
    expect(formatDuration(125_000)).toBe('2 min 5 s');
  });
});

describe('MeshStep', () => {
  let fixture: ComponentFixture<MeshStep> | undefined;
  let http: HttpTestingController;
  let store: SetupStore;
  let el: HTMLElement;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        { provide: MATERIAL_ANIMATIONS, useValue: { animationsDisabled: true } },
        provideRouter([]),
        SetupStore,
      ],
    });
    http = TestBed.inject(HttpTestingController);
    store = TestBed.inject(SetupStore);
  });

  afterEach(() => {
    try {
      fixture?.destroy();
      TestBed.resetTestingModule();
      http.verify();
    } finally {
      vi.useRealTimers();
    }
  });

  async function open(parts: Part[] = ALL) {
    store.load(SETUP_ID);
    (await sent(URL)).flush(readySetup({ parts }));
    fixture = TestBed.createComponent(MeshStep);
    el = fixture.nativeElement as HTMLElement;
    await settle();
  }

  function sent(url: string) {
    return vi.waitFor(() => http.expectOne(url));
  }

  async function settle() {
    await new Promise((resolve) => setTimeout(resolve));
    await fixture!.whenStable();
    fixture!.detectChanges();
  }

  function text(node: Element | null): string {
    return (node?.textContent ?? '').replace(/\s+/g, ' ').trim();
  }

  function rows(): HTMLElement[] {
    return [...el.querySelectorAll<HTMLElement>('[data-part]')];
  }

  function field(index: number): HTMLInputElement {
    return rows()[index].querySelector('input') as HTMLInputElement;
  }

  /** The text of the elements that describe a control. */
  function described(node: Element): string {
    return (node.getAttribute('aria-describedby') ?? '')
      .split(' ')
      .map((id) => text(document.getElementById(id)))
      .join(' ');
  }

  async function type(index: number, value: string, leave: 'blur' | 'enter' = 'blur') {
    const input = field(index);
    input.value = value;
    input.dispatchEvent(new Event('input'));
    input.dispatchEvent(
      leave === 'blur' ? new Event('blur') : new KeyboardEvent('keydown', { key: 'Enter' }),
    );
    await settle();
  }

  /** Answer a save and the read of the setup that follows it. */
  async function saved(part: Part, size: number, parts: Part[]) {
    const request = await sent(partUrl(part));
    expect([request.request.method, request.request.body]).toEqual([
      'PATCH',
      { max_mesh_size_mm: size },
    ]);
    request.flush({ ...part, max_mesh_size_mm: size });
    (await sent(URL)).flush(readySetup({ parts }));
    await settle();
  }

  it('REQ-SI-070: every part shows its default, the unit and the sizes allowed', async () => {
    await open();
    expect(rows().map((row) => text(row.querySelector('[data-name]')))).toEqual([
      'Housing',
      'Seating',
      'O-Ring',
    ]);
    expect([0, 1, 2].map((i) => field(i).value)).toEqual(['0.45', '0.4', '0.15']);
    for (const row of rows()) {
      expect(text(row)).toContain('mm');
    }
    expect(text(rows()[2])).toContain('0.01 to 17.9 mm');
    expect(described(field(2))).toContain('0.01 to 17.9 mm');
    expect(field(2).getAttribute('aria-label')).toBe('Maximum mesh size of O-Ring in mm');
  });

  it('REQ-SI-071: a size is saved on blur and on Enter', async () => {
    await open();
    await type(2, '0.1');
    await saved(RING, 0.1, [HOUSING, SEATING, { ...RING, max_mesh_size_mm: 0.1 }]);
    expect(field(2).value).toBe('0.1');

    await type(1, '1,0', 'enter'); // a decimal comma is read as a point
    await saved(SEATING, 1, [
      HOUSING,
      { ...SEATING, max_mesh_size_mm: 1 },
      { ...RING, max_mesh_size_mm: 0.1 },
    ]);
    expect(field(1).value).toBe('1');
  });

  it('REQ-SI-071: an unchanged size is not sent', async () => {
    await open();
    await type(0, '0.45');
    await type(0, ' 0.450 ', 'enter');
    http.expectNone(partUrl(HOUSING));
  });

  it('REQ-SI-072: zero, negative, text, too small and too large are flagged with the reason, not sent', async () => {
    await open();
    for (const value of ['0', '-1', 'fine', '', '0.0099', '1e-9']) {
      await type(2, value);
      expect(text(rows()[2].querySelector('[role="alert"]'))).toBe(
        'Enter a number of at least 0.01 mm.',
      );
      expect(field(2).getAttribute('aria-invalid')).toBe('true');
    }
    await type(2, '17.91');
    expect(text(rows()[2].querySelector('[role="alert"]'))).toBe(
      'Enter at most 17.9 mm, the largest dimension of the part.',
    );
    expect(described(field(2))).toContain('Enter at most 17.9 mm');
    http.expectNone(partUrl(RING));

    // The largest dimension itself is allowed; the flag goes away.
    await type(2, '17.9');
    await saved(RING, 17.9, [HOUSING, SEATING, { ...RING, max_mesh_size_mm: 17.9 }]);
    expect(text(rows()[2].querySelector('[role="alert"]'))).toBe('');
    expect(field(2).getAttribute('aria-invalid')).toBeNull();
  });

  it('REQ-SI-072: a part smaller than the minimum keeps 0.01 mm and cannot be changed', async () => {
    const speck = {
      ...RING,
      dimensions_mm: { x: 0.005, y: 0.004, z: 0.003 },
      max_mesh_size_mm: 0.01,
    };
    await open([HOUSING, SEATING, speck]);
    expect(text(rows()[2])).not.toContain('0.01 to');
    expect(text(rows()[2])).toContain('Smaller than 0.01 mm, so it keeps 0.01 mm');
    expect(described(field(2))).toContain('Smaller than 0.01 mm, so it keeps 0.01 mm');
    expect(field(2).readOnly).toBe(true);
    await type(2, '0.005');
    http.expectNone(partUrl(speck));
    expect(text(rows()[2].querySelector('[role="alert"]'))).toBe('');
    // The other parts are unchanged.
    expect(field(0).readOnly).toBe(false);
    expect(text(rows()[0])).toContain('0.01 to 21.84 mm');
  });

  it('REQ-SI-072: the smallest size allowed can be entered', async () => {
    await open();
    await type(2, '0.01');
    await saved(RING, 0.01, [HOUSING, SEATING, { ...RING, max_mesh_size_mm: 0.01 }]);
    expect(text(rows()[2].querySelector('[role="alert"]'))).toBe('');
  });

  it('REQ-SI-072: the limit that is shown can be entered', async () => {
    const odd = { ...RING, dimensions_mm: { x: 12.3456789, y: 1.5, z: 12.3456789 } };
    await open([HOUSING, SEATING, odd]);
    expect(text(rows()[2])).toContain('0.01 to 12.3456 mm');
    await type(2, '12.3457');
    expect(text(rows()[2])).toContain('Enter at most 12.3456 mm');
    http.expectNone(partUrl(RING));
    await type(2, '12.3456');
    await saved(odd, 12.3456, [HOUSING, SEATING, { ...odd, max_mesh_size_mm: 12.3456 }]);
  });

  it('REQ-SI-072: a 422 of the server is shown at the field, which keeps the value', async () => {
    await open();
    await type(2, '0.5');
    (await sent(partUrl(RING))).flush(
      {
        status: 422,
        errors: [
          {
            field: 'body.max_mesh_size_mm',
            message:
              'The maximum mesh size cannot be larger than the largest dimension of the part (0.4 mm).',
          },
        ],
      },
      { status: 422, statusText: 'Unprocessable Content' },
    );
    await settle();
    expect(text(rows()[2].querySelector('[role="alert"]'))).toContain('(0.4 mm)');
    expect(field(2).value).toBe('0.5');
    expect(text(rows()[0].querySelector('[role="alert"]'))).toBe('');
  });

  it('a failed save says so at the field', async () => {
    await open();
    await type(0, '0.7');
    (await sent(partUrl(HOUSING))).flush({}, { status: 503, statusText: 'Unavailable' });
    await settle();
    expect(text(rows()[0].querySelector('[role="alert"]'))).toBe('Could not save. Try again.');
    expect(field(0).value).toBe('0.7');
  });

  it('REQ-SI-094: a size changed while another save is running is saved after it', async () => {
    await open();
    await type(0, '0.7');
    const first = await sent(partUrl(HOUSING));
    await type(2, '0.1'); // the first save has not been answered yet
    http.expectNone(partUrl(RING));

    first.flush({ ...HOUSING, max_mesh_size_mm: 0.7 });
    const changed = [{ ...HOUSING, max_mesh_size_mm: 0.7 }, SEATING, RING];
    (await sent(URL)).flush(readySetup({ parts: changed }));
    await settle();
    await saved(RING, 0.1, [changed[0], SEATING, { ...RING, max_mesh_size_mm: 0.1 }]);
    expect([field(0).value, field(2).value]).toEqual(['0.7', '0.1']);
  });

  it('REQ-SI-094: a size entered during a save is still saved when the step is left', async () => {
    await open();
    await type(0, '0.7');
    const first = await sent(partUrl(HOUSING));
    await type(2, '0.1'); // waits for the first save
    fixture!.destroy(); // the user goes on to another step

    first.flush({ ...HOUSING, max_mesh_size_mm: 0.7 });
    const second = await sent(partUrl(RING));
    expect(second.request.body).toEqual({ max_mesh_size_mm: 0.1 });
    second.flush({ ...RING, max_mesh_size_mm: 0.1 });
    await new Promise((resolve) => setTimeout(resolve));
    for (const read of http.match(URL)) {
      read.flush(
        readySetup({
          parts: [
            { ...HOUSING, max_mesh_size_mm: 0.7 },
            SEATING,
            { ...RING, max_mesh_size_mm: 0.1 },
          ],
        }),
      );
    }
    expect(store.parts()[2].max_mesh_size_mm).toBe(0.1);
  });

  it('REQ-SI-094: of two sizes entered for a part during a save, the last one is saved', async () => {
    await open();
    await type(0, '0.7');
    const first = await sent(partUrl(HOUSING));
    await type(2, '0.1');
    await type(2, '0.2');
    await type(1, '0.4'); // back to its saved value: nothing to send
    first.flush({ ...HOUSING, max_mesh_size_mm: 0.7 });
    const changed = [{ ...HOUSING, max_mesh_size_mm: 0.7 }, SEATING, RING];
    (await sent(URL)).flush(readySetup({ parts: changed }));
    await settle();
    await saved(RING, 0.2, [changed[0], SEATING, { ...RING, max_mesh_size_mm: 0.2 }]);
    http.expectNone(partUrl(SEATING));
  });

  it('focusing a field selects its part, and the selected part is marked', async () => {
    await open();
    field(1).dispatchEvent(new Event('focus'));
    await settle();
    expect(store.selectedPartId()).toBe(SEATING.part_id);
    expect(rows().map((row) => row.classList.contains('selected'))).toEqual([false, true, false]);
  });

  it('REQ-ME-063: generate only when may_change and ready', async () => {
    await open();
    const generate = el.querySelector('.generation .actions button') as HTMLButtonElement;
    expect(generate.disabled).toBe(false);

    store.load(SETUP_ID);
    (await sent(URL)).flush(othersSetup({ parts: ALL }));
    await settle();
    expect(
      (el.querySelector('.generation .actions button') as HTMLButtonElement | null)?.disabled ??
        true,
    ).toBe(true);
  });

  it('REQ-ME-064: polls while generating or while analysis is pending', async () => {
    await open();
    vi.useFakeTimers();

    (el.querySelector('.generation .actions button') as HTMLButtonElement).click();
    await Promise.resolve();
    http.expectOne(`${URL}/mesh`).flush({
      state: 'generating',
      preview_available: false,
      may_change: true,
      parts: [],
    });
    await Promise.resolve();
    http.expectOne(URL).flush(
      readySetup({
        parts: ALL,
        mesh: {
          state: 'generating',
          preview_available: false,
          may_change: true,
          parts: [],
        },
      }),
    );

    http.expectNone(URL);
    vi.advanceTimersByTime(POLL_INTERVAL_MS);
    http.expectOne(URL).flush(
      readySetup({
        parts: ALL,
        mesh: {
          state: 'ready',
          kind: 'sector',
          sector_angle_deg: 3,
          total_elements: 100,
          total_nodes: 200,
          preview_available: true,
          may_change: true,
          parts: [],
        },
      }),
    );
    fixture!.detectChanges();
  });

  it('REQ-ME-013: a refused start shows the reason and reads the setup again', async () => {
    await open();
    (el.querySelector('.generation .actions button') as HTMLButtonElement).click();
    (await sent(`${URL}/mesh`)).flush(
      {
        status: 422,
        title: 'Unprocessable Entity',
        detail: 'Part O-Ring is not a solid of revolution about a common axis.',
      },
      { status: 422, statusText: 'Unprocessable Content' },
    );
    // The start may have submitted the geometry analysis again (REQ-ME-016).
    (await sent(URL)).flush(readySetup({ parts: ALL }));
    await settle();
    expect(text(el.querySelector('.generation .refusal'))).toBe(
      'Part O-Ring is not a solid of revolution about a common axis.',
    );
  });

  it('REQ-ME-014: shows that the mesh is a sector and its angle', async () => {
    store.load(SETUP_ID);
    (await sent(URL)).flush(
      readySetup({
        parts: ALL,
        mesh: {
          state: 'ready',
          kind: 'sector',
          sector_angle_deg: 3,
          total_elements: 1200,
          total_nodes: 900,
          preview_available: true,
          may_change: true,
          parts: [],
        },
      }),
    );
    fixture = TestBed.createComponent(MeshStep);
    el = fixture.nativeElement as HTMLElement;
    await settle();
    expect(text(el.querySelector('.generation .status'))).toBe(
      'Ready: 3° sector, 1200 elements, 900 nodes',
    );
  });

  it('REQ-ME-064: shows the time since the generation was started', async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date('2026-12-18T12:01:05Z'));
    store.load(SETUP_ID);
    http.expectOne(URL).flush(
      readySetup({
        parts: ALL,
        mesh: {
          state: 'generating',
          started_at: '2026-12-18T12:00:00Z',
          preview_available: false,
          may_change: true,
          parts: [],
        },
      }),
    );
    fixture = TestBed.createComponent(MeshStep);
    el = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
    expect(text(el.querySelector('.generation .status'))).toBe('Generating for 1 min 5 s');
    vi.advanceTimersByTime(1000);
    http.expectOne(URL).flush(store.setup());
    fixture.detectChanges();
    expect(text(el.querySelector('.generation .status'))).toBe('Generating for 1 min 6 s');
    // REQ-ME-065: the live region holds the state only, so it is not read out each second.
    const live = el.querySelector('.generation .status [role="status"]');
    expect(text(live)).toBe('Generating');
    expect(live?.contains(el.querySelector('.generation .status .elapsed'))).toBe(false);
  });

  it('REQ-ME-064: polls while geometry analysis is pending and says so', async () => {
    vi.useFakeTimers();
    store.load(SETUP_ID);
    http
      .expectOne(URL)
      .flush(
        readySetup({ parts: ALL, geometry_analysis: { state: 'pending', failure_detail: null } }),
      );
    fixture = TestBed.createComponent(MeshStep);
    el = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
    expect(text(el.querySelector('.generation .analysis'))).toContain(
      'The geometry analysis is not ready yet.',
    );

    http.expectNone(URL);
    vi.advanceTimersByTime(POLL_INTERVAL_MS);
    http
      .expectOne(URL)
      .flush(
        readySetup({ parts: ALL, geometry_analysis: { state: 'ready', failure_detail: null } }),
      );
    fixture!.detectChanges();
    expect(el.querySelector('.generation .analysis')).toBeNull();
    vi.advanceTimersByTime(POLL_INTERVAL_MS);
    http.expectNone(URL);
  });

  it('REQ-ME-016: a failed geometry analysis shows its reason, and a start retries it', async () => {
    store.load(SETUP_ID);
    (await sent(URL)).flush(
      readySetup({
        parts: ALL,
        geometry_analysis: { state: 'failed', failure_detail: 'The analysis did not finish.' },
      }),
    );
    fixture = TestBed.createComponent(MeshStep);
    el = fixture.nativeElement as HTMLElement;
    await settle();
    expect(text(el.querySelector('.generation .analysis'))).toContain(
      'The analysis did not finish.',
    );
    const generate = el.querySelector('.generation .actions button') as HTMLButtonElement;
    expect(generate.disabled).toBe(false);
    expect(text(el.querySelector('.generation .analysis'))).toContain(
      'Generate mesh starts the analysis again.',
    );
  });

  it('REQ-ME-030: shows totals and per-part stats when ready', async () => {
    store.load(SETUP_ID);
    (await sent(URL)).flush(
      readySetup({
        parts: ALL,
        mesh: {
          state: 'ready',
          kind: 'sector',
          sector_angle_deg: 3,
          total_elements: 1200,
          total_nodes: 900,
          preview_available: true,
          may_change: true,
          parts: [
            {
              part_id: RING.part_id,
              part_name: 'O-Ring',
              max_mesh_size_mm: 0.1,
              element_count: 400,
              node_count: 300,
              element_types: { hex8: 400 },
              quality_min: 0.5,
              quality_mean: 0.7,
              quality_below_threshold: 0,
            },
          ],
        },
      }),
    );
    fixture = TestBed.createComponent(MeshStep);
    el = fixture.nativeElement as HTMLElement;
    await settle();
    expect(text(el.querySelector('.generation'))).toContain('1200');
    expect(text(el.querySelector('.generation'))).toContain('O-Ring');
    expect(text(el.querySelector('.generation'))).toContain('sector');
  });

  it('REQ-ME-042: a part can be hidden and shown again in the mesh view', async () => {
    store.load(SETUP_ID);
    (await sent(URL)).flush(
      readySetup({
        parts: ALL,
        mesh: { state: 'ready', preview_available: true, may_change: true, parts: [] },
      }),
    );
    fixture = TestBed.createComponent(MeshStep);
    el = fixture.nativeElement as HTMLElement;
    store.setPreviewMode('mesh');
    await settle();
    const boxes = [...el.querySelectorAll<HTMLInputElement>('.visibility mat-checkbox input')];
    expect(boxes.map((box) => box.checked)).toEqual([true, true, true]);
    boxes[2].click();
    await settle();
    expect(store.hiddenBodyIds()).toEqual([RING.body_id]);
    expect(boxes[2].checked).toBe(false);
    boxes[2].click();
    await settle();
    expect(store.hiddenBodyIds()).toEqual([]);
  });

  it('REQ-ME-042: the part list for hiding is there whenever the mesh view is on, also while regenerating', async () => {
    const mesh = (state: string) =>
      readySetup({
        parts: ALL,
        mesh: { state, preview_available: true, may_change: true, parts: [] },
      });
    store.load(SETUP_ID);
    (await sent(URL)).flush(mesh('ready'));
    fixture = TestBed.createComponent(MeshStep);
    el = fixture.nativeElement as HTMLElement;
    await settle();
    expect(el.querySelector('.visibility')).toBeNull(); // geometry view: the boxes would do nothing

    store.setPreviewMode('mesh');
    store.refresh();
    (await sent(URL)).flush(mesh('generating'));
    await settle();
    expect(el.querySelectorAll('.visibility mat-checkbox')).toHaveLength(3);
  });

  it('REQ-ME-065: the actions are theme buttons, Generate mesh the main one', async () => {
    store.load(SETUP_ID);
    (await sent(URL)).flush(
      readySetup({
        parts: ALL,
        mesh: {
          state: 'failed',
          preview_available: false,
          may_change: true,
          failure_detail: 'Too thin.',
          parts: [],
        },
      }),
    );
    fixture = TestBed.createComponent(MeshStep);
    el = fixture.nativeElement as HTMLElement;
    await settle();
    const button = (name: string) =>
      [...el.querySelectorAll('.generation button')].find((b) => text(b) === name);
    expect(button('Generate mesh')?.hasAttribute('mat-flat-button')).toBe(true);
    expect(button('Delete mesh')?.hasAttribute('mat-stroked-button')).toBe(true);
    expect(button('Dismiss failure note')?.hasAttribute('mat-button')).toBe(true);
  });

  it('REQ-ME-030: a generation time of 0 ms is still shown', async () => {
    store.load(SETUP_ID);
    (await sent(URL)).flush(
      readySetup({
        parts: ALL,
        mesh: {
          state: 'ready',
          generated_at: '2026-12-18T12:00:00Z',
          duration_ms: 0,
          preview_available: true,
          may_change: true,
          parts: [],
        },
      }),
    );
    fixture = TestBed.createComponent(MeshStep);
    el = fixture.nativeElement as HTMLElement;
    await settle();
    expect(text(el.querySelector('.generation .made'))).toMatch(/ in 0 ms$/);
  });

  it('REQ-ME-030, REQ-ME-031: shows when and how fast the mesh was made, and per part its types, size used and quality', async () => {
    const generatedAt = '2026-12-18T12:00:00Z';
    store.load(SETUP_ID);
    (await sent(URL)).flush(
      readySetup({
        parts: ALL,
        mesh: {
          state: 'ready',
          kind: 'sector',
          sector_angle_deg: 3,
          generated_at: generatedAt,
          duration_ms: 4200,
          total_elements: 400,
          total_nodes: 300,
          preview_available: true,
          may_change: true,
          parts: [
            {
              part_id: RING.part_id,
              part_name: 'O-Ring',
              max_mesh_size_mm: 0.1,
              element_count: 400,
              node_count: 300,
              element_types: { hex8: 380, penta6: 20 },
              quality_min: 0.12,
              quality_mean: 0.7,
              quality_below_threshold: 3,
            },
          ],
        },
      }),
    );
    fixture = TestBed.createComponent(MeshStep);
    el = fixture.nativeElement as HTMLElement;
    await settle();
    expect(text(el.querySelector('.generation .made'))).toBe(
      `Generated ${new DatePipe('en-US').transform(generatedAt, 'medium')} in 4.2 s`.replace(
        /\s+/g,
        ' ',
      ),
    );
    const headers = [...el.querySelectorAll('.generation th')].map((th) => text(th));
    expect(headers).toEqual([
      'Part',
      'Elements',
      'Nodes',
      'Element types',
      'Maximum size used',
      'Quality min / mean',
      'Below threshold',
    ]);
    const cells = [...el.querySelectorAll('.generation tbody td')].map((td) => text(td));
    expect(cells).toEqual([
      'O-Ring',
      '400',
      '300',
      'hex8 380, penta6 20',
      '0.1 mm',
      '0.12 / 0.70',
      '3',
    ]);
  });

  it('REQ-ME-032: a warning names each part with elements below the quality threshold', async () => {
    const stats = (part: Part, below: number) => ({
      part_id: part.part_id,
      part_name: part.name,
      max_mesh_size_mm: part.max_mesh_size_mm,
      element_count: 100,
      node_count: 80,
      element_types: { hex8: 100 },
      quality_min: 0.2,
      quality_mean: 0.8,
      quality_below_threshold: below,
    });
    store.load(SETUP_ID);
    (await sent(URL)).flush(
      readySetup({
        parts: ALL,
        mesh: {
          state: 'ready',
          preview_available: true,
          may_change: true,
          parts: [stats(HOUSING, 0), stats(SEATING, 1), stats(RING, 3)],
        },
      }),
    );
    fixture = TestBed.createComponent(MeshStep);
    el = fixture.nativeElement as HTMLElement;
    await settle();
    const warning = el.querySelector('.generation .quality-warning');
    expect(text(warning)).toBe(
      'Seating (1) and O-Ring (3) have elements below the quality threshold. The mesh can still be used; a smaller maximum size may improve it.',
    );
    expect(text(el.querySelector('.generation .status'))).toContain('Ready');
  });

  it('REQ-ME-032: no quality warning when every element is above the threshold', async () => {
    store.load(SETUP_ID);
    (await sent(URL)).flush(
      readySetup({
        parts: ALL,
        mesh: { state: 'ready', preview_available: true, may_change: true, parts: [] },
      }),
    );
    fixture = TestBed.createComponent(MeshStep);
    el = fixture.nativeElement as HTMLElement;
    await settle();
    expect(el.querySelector('.generation .quality-warning')).toBeNull();
  });

  it('REQ-ME-051: shows out_of_date reason', async () => {
    store.load(SETUP_ID);
    (await sent(URL)).flush(
      readySetup({
        parts: ALL,
        mesh: {
          state: 'out_of_date',
          preview_available: true,
          may_change: true,
          out_of_date_reason: 'An input of the mesh has changed.',
          parts: [],
        },
      }),
    );
    fixture = TestBed.createComponent(MeshStep);
    el = fixture.nativeElement as HTMLElement;
    await settle();
    expect(text(el.querySelector('.generation'))).toContain('An input of the mesh has changed.');
  });

  it('REQ-ME-055: delete control when may_change', async () => {
    store.load(SETUP_ID);
    (await sent(URL)).flush(
      readySetup({
        parts: ALL,
        mesh: {
          state: 'ready',
          preview_available: true,
          may_change: true,
          total_elements: 10,
          parts: [],
        },
      }),
    );
    fixture = TestBed.createComponent(MeshStep);
    el = fixture.nativeElement as HTMLElement;
    await settle();
    expect(text(el.querySelector('.generation .actions'))).toContain('Delete mesh');
  });

  it('REQ-ME-027: failure note vs error state', async () => {
    store.load(SETUP_ID);
    (await sent(URL)).flush(
      readySetup({
        parts: ALL,
        mesh: {
          state: 'failed',
          preview_available: false,
          may_change: true,
          failure_detail: 'Could not mesh part O-Ring.',
          parts: [],
        },
      }),
    );
    fixture = TestBed.createComponent(MeshStep);
    el = fixture.nativeElement as HTMLElement;
    await settle();
    expect(text(el.querySelector('.generation [role="alert"]'))).toContain('Could not mesh');
  });

  it('REQ-ME-027: a failure next to a kept mesh is a neutral note, not an error', async () => {
    store.load(SETUP_ID);
    (await sent(URL)).flush(
      readySetup({
        parts: ALL,
        mesh: {
          state: 'out_of_date',
          preview_available: true,
          may_change: true,
          total_elements: 10,
          failure_detail: 'Could not mesh part O-Ring.',
          parts: [],
        },
      }),
    );
    fixture = TestBed.createComponent(MeshStep);
    el = fixture.nativeElement as HTMLElement;
    await settle();
    const note = el.querySelector('.generation .failure');
    expect(text(note)).toContain('Could not mesh part O-Ring.');
    expect(note?.getAttribute('role')).toBe('status');
    expect(note?.classList.contains('error')).toBe(false);
    expect(el.querySelector('.generation [role="alert"]')).toBeNull();
  });

  it('REQ-ME-063: when the setup is not ready, the hint links to the readiness summary', async () => {
    store.load(SETUP_ID);
    (await sent(URL)).flush(
      readySetup({
        parts: ALL,
        readiness: {
          ready: false,
          findings: [
            {
              code: 'material_missing',
              severity: 'blocking',
              step: 'materials',
              message: 'O-Ring has no material.',
            },
          ],
        },
      }),
    );
    fixture = TestBed.createComponent(MeshStep);
    el = fixture.nativeElement as HTMLElement;
    await settle();
    expect((el.querySelector('.generation .actions button') as HTMLButtonElement).disabled).toBe(
      true,
    );
    const link = el.querySelector<HTMLAnchorElement>('.generation .hint a');
    expect(text(link)).toBe('readiness summary');
    expect(link?.getAttribute('href')).toBe(`/setups/${SETUP_ID}/readiness`);
  });

  it('REQ-ME-063: someone who is not the owner is told why there is no Generate mesh', async () => {
    store.load(SETUP_ID);
    (await sent(URL)).flush(othersSetup({ parts: ALL }));
    fixture = TestBed.createComponent(MeshStep);
    el = fixture.nativeElement as HTMLElement;
    await settle();
    expect(el.querySelector('.generation .actions')).toBeNull();
    expect(text(el.querySelector('.generation .owner-only'))).toBe(
      'Only the owner of this setup can generate, delete or dismiss its mesh.',
    );
  });

  it('REQ-ME-024: dismiss control', async () => {
    store.load(SETUP_ID);
    (await sent(URL)).flush(
      readySetup({
        parts: ALL,
        mesh: {
          state: 'failed',
          preview_available: false,
          may_change: true,
          failure_detail: 'Too thin.',
          parts: [],
        },
      }),
    );
    fixture = TestBed.createComponent(MeshStep);
    el = fixture.nativeElement as HTMLElement;
    await settle();
    expect(text(el.querySelector('.generation'))).toContain('Dismiss');
  });
});
