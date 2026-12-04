import { TestBed } from '@angular/core/testing';
import { Component } from '@angular/core';
import { provideHttpClient } from '@angular/common/http';
import { MATERIAL_ANIMATIONS } from '@angular/material/core';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { Router, provideRouter } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import type { ApiSchemas } from '../../../core/api/api-client';
import { SETUP_ID, emptySetup } from '../testing/setup-fixtures';
import { SetupList, copyName } from './setup-list';

@Component({ template: '' })
class Blank {}

const SUMMARY: ApiSchemas['SetupSummary'] = {
  setup_id: SETUP_ID,
  name: 'O-ring seal',
  part_count: 3,
  ready: false,
  geometry_filename: 'seal.step',
  created_at: '2026-12-03T10:00:00Z',
  updated_at: '2026-12-03T11:30:00Z',
};
const OTHER: ApiSchemas['SetupSummary'] = {
  ...SUMMARY,
  setup_id: '99999999-9999-4999-8999-999999999999',
  name: 'Bracket',
  part_count: 0,
  ready: true,
};

describe('SetupList page', () => {
  let harness: RouterTestingHarness;
  let http: HttpTestingController;
  let el: HTMLElement;

  beforeEach(async () => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        { provide: MATERIAL_ANIMATIONS, useValue: { animationsDisabled: true } },
        provideRouter([
          { path: 'setups', component: SetupList },
          { path: '**', component: Blank },
        ]),
      ],
    });
    http = TestBed.inject(HttpTestingController);
    harness = await RouterTestingHarness.create();
  });

  afterEach(() => http.verify());

  async function open(rows: ApiSchemas['SetupSummary'][]) {
    const opened = harness.navigateByUrl('/setups', SetupList);
    (await sent('/api/v1/setups')).flush(rows);
    await opened;
    await settle();
    el = harness.routeNativeElement as HTMLElement;
  }

  /** The request to `url`, once the component has sent it. */
  function sent(url: string) {
    return vi.waitFor(() => http.expectOne(url));
  }

  /** Lets promise chains and change detection finish. */
  async function settle() {
    await new Promise((resolve) => setTimeout(resolve));
    await harness.fixture.whenStable();
    harness.detectChanges();
  }

  function overlay(): HTMLElement {
    return document.querySelector('.cdk-overlay-container') as HTMLElement;
  }

  /** A button by its visible text (icon names are not part of it) or its aria-label. */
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

  async function typeName(value: string) {
    const input = overlay().querySelector('input') as HTMLInputElement;
    input.value = value;
    input.dispatchEvent(new Event('input'));
    await settle();
  }

  it('REQ-SI-001: lists setups with name, part count, ready state and last change', async () => {
    await open([SUMMARY, OTHER]);
    const rows = [...el.querySelectorAll('tbody tr')];
    expect(rows.length).toBe(2);
    expect(rows[0].textContent).toContain('O-ring seal');
    expect(rows[0].textContent).toContain('3');
    expect(rows[0].textContent).toContain('Not ready');
    expect(rows[1].textContent).toContain('Ready');
    expect(rows[0].querySelector('a')?.getAttribute('href')).toBe(`/setups/${SETUP_ID}`);
    expect(rows[0].querySelector('time')?.getAttribute('datetime')).toBe('2026-12-03T11:30:00Z');
  });

  it('shows an empty state with the primary action when there are no setups', async () => {
    await open([]);
    expect(el.querySelector('table')).toBeNull();
    expect(el.textContent).toContain('No setups yet');
    expect(button(el, 'New setup')).toBeTruthy();
  });

  it('shows a message and a retry when the list cannot be loaded', async () => {
    const opened = harness.navigateByUrl('/setups', SetupList);
    (await sent('/api/v1/setups')).flush({}, { status: 503, statusText: 'Unavailable' });
    await opened;
    await settle();
    el = harness.routeNativeElement as HTMLElement;
    expect(el.querySelector('[role="alert"]')?.textContent).toContain('could not be loaded');
    button(el, 'Try again').click();
    (await sent('/api/v1/setups')).flush([SUMMARY]);
    await settle();
    expect(el.querySelectorAll('tbody tr').length).toBe(1);
  });

  it('REQ-SI-001: creating a setup opens its workspace', async () => {
    await open([]);
    button(el, 'New setup').click();
    await settle();
    await typeName('  Seal v2 ');
    button(overlay(), 'Create').click();
    const request = await sent('/api/v1/setups');
    expect(request.request.body).toEqual({ name: 'Seal v2' });
    request.flush(emptySetup({ name: 'Seal v2' }));
    await settle();
    expect(TestBed.inject(Router).url).toBe(`/setups/${SETUP_ID}`);
  });

  it('REQ-SI-003: an empty name is not sent, and a 422 message is shown at the name field', async () => {
    await open([]);
    button(el, 'New setup').click();
    await settle();
    button(overlay(), 'Create').click();
    await settle();
    http.expectNone('/api/v1/setups');
    expect(overlay().querySelector('mat-error')?.textContent).toContain('Enter a name');

    await typeName('x'.repeat(100));
    button(overlay(), 'Create').click();
    (await sent('/api/v1/setups')).flush(
      {
        status: 422,
        errors: [{ field: 'body.name', message: 'A name has at most 100 characters.' }],
      },
      { status: 422, statusText: 'Unprocessable Content' },
    );
    await settle();
    expect(overlay().querySelector('mat-error')?.textContent).toContain('at most 100 characters');
    expect(overlay().querySelector('mat-dialog-container')).not.toBeNull(); // stays open
  });

  it('REQ-SI-002: renaming a setup updates its row', async () => {
    await open([SUMMARY]);
    button(el, 'Rename O-ring seal').click();
    await settle();
    expect((overlay().querySelector('input') as HTMLInputElement).value).toBe('O-ring seal');
    await typeName('Seal final');
    button(overlay(), 'Rename').click();
    const request = await sent(`/api/v1/setups/${SETUP_ID}`);
    expect([request.request.method, request.request.body]).toEqual([
      'PATCH',
      { name: 'Seal final' },
    ]);
    request.flush(emptySetup({ name: 'Seal final' }));
    await settle();
    (await sent('/api/v1/setups')).flush([{ ...SUMMARY, name: 'Seal final' }]);
    await settle();
    expect(el.querySelector('tbody tr')?.textContent).toContain('Seal final');
  });

  it('REQ-SI-006: duplicating offers the default name, calls the endpoint and opens the copy', async () => {
    await open([SUMMARY]);
    button(el, 'Duplicate O-ring seal').click();
    await settle();
    expect((overlay().querySelector('input') as HTMLInputElement).value).toBe('O-ring seal copy');
    button(overlay(), 'Duplicate').click();
    const request = await sent(`/api/v1/setups/${SETUP_ID}/duplicate`);
    expect([request.request.method, request.request.body]).toEqual([
      'POST',
      { name: 'O-ring seal copy' },
    ]);
    request.flush(emptySetup({ setup_id: OTHER.setup_id, name: 'O-ring seal copy' }));
    await settle();
    expect(TestBed.inject(Router).url).toBe(`/setups/${OTHER.setup_id}`);
  });

  it('REQ-SI-006: the copy can be given another name', async () => {
    await open([SUMMARY]);
    button(el, 'Duplicate O-ring seal').click();
    await settle();
    await typeName(' Friction 0.01 ');
    button(overlay(), 'Duplicate').click();
    const request = await sent(`/api/v1/setups/${SETUP_ID}/duplicate`);
    expect(request.request.body).toEqual({ name: 'Friction 0.01' });
    request.flush(emptySetup({ setup_id: OTHER.setup_id, name: 'Friction 0.01' }));
    await settle();
  });

  it('REQ-SI-008: a refused duplication is explained in the dialog, which stays open', async () => {
    await open([SUMMARY]);
    button(el, 'Duplicate O-ring seal').click();
    await settle();
    button(overlay(), 'Duplicate').click();
    (await sent(`/api/v1/setups/${SETUP_ID}/duplicate`)).flush(
      { status: 409, detail: 'The geometry of this setup is still being processed.' },
      { status: 409, statusText: 'Conflict' },
    );
    await settle();
    expect(overlay().querySelector('[role="alert"]')?.textContent).toContain(
      'still being processed',
    );
    expect(overlay().querySelector('mat-dialog-container')).not.toBeNull();
    expect(TestBed.inject(Router).url).toBe('/setups');
  });

  it('REQ-SI-006: the default name of a copy always fits the length of a name', () => {
    expect(copyName('Seal')).toBe('Seal copy');
    expect(copyName('n'.repeat(100))).toBe('n'.repeat(95) + ' copy');
    expect(copyName('n'.repeat(94) + ' tail')).toBe('n'.repeat(94) + ' copy');
  });

  it('REQ-SI-002: deleting asks for confirmation first', async () => {
    await open([SUMMARY, OTHER]);
    button(el, 'Delete O-ring seal').click();
    await settle();
    expect(overlay().textContent).toContain('O-ring seal');
    button(overlay(), 'Cancel').click();
    await settle();
    http.expectNone(`/api/v1/setups/${SETUP_ID}`);

    button(el, 'Delete O-ring seal').click();
    await settle();
    button(overlay(), 'Delete').click();
    const request = await sent(`/api/v1/setups/${SETUP_ID}`);
    expect(request.request.method).toBe('DELETE');
    request.flush(null, { status: 204, statusText: 'No Content' });
    await settle();
    (await sent('/api/v1/setups')).flush([OTHER]);
    await settle();
    expect(el.querySelectorAll('tbody tr').length).toBe(1);
  });
});
