import { Component } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { MATERIAL_ANIMATIONS } from '@angular/material/core';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { Router, provideRouter } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import type { ApiSchemas } from '../../../core/api/api-client';
import { SetupStore } from '../setup.store';
import { PARTS, SETUP_ID, readySetup } from '../testing/setup-fixtures';
import { ReadinessStep } from './readiness-step';

const URL = `/api/v1/setups/${SETUP_ID}`;
type Finding = ApiSchemas['Finding'];
type Readiness = ApiSchemas['ReadinessReport'];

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
const UNUSED: Finding = {
  code: 'part_unused',
  severity: 'warning',
  message: 'Assembly has no fixation, movement, force or contact.',
  step: 'loads',
  part_id: PARTS[0].part_id,
};

const TOO_SMALL: Finding = {
  code: 'part_below_min_mesh_size',
  severity: 'warning',
  message:
    'Assembly.3 is smaller than 0.01 mm, the smallest mesh size, so its mesh size is larger than the part. Check that it belongs to the model.',
  step: 'mesh',
  part_id: PARTS[2].part_id,
};

@Component({ template: '' })
class Blank {}

describe('ReadinessStep', () => {
  let harness: RouterTestingHarness;
  let http: HttpTestingController;
  let store: SetupStore;
  let el: HTMLElement;

  beforeEach(async () => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        { provide: MATERIAL_ANIMATIONS, useValue: { animationsDisabled: true } },
        provideRouter([
          { path: 'setups/:setupId/readiness', component: ReadinessStep },
          { path: '**', component: Blank },
        ]),
        SetupStore,
      ],
    });
    http = TestBed.inject(HttpTestingController);
    store = TestBed.inject(SetupStore);
    harness = await RouterTestingHarness.create();
  });

  afterEach(() => http.verify());

  async function open(readiness: Readiness) {
    store.load(SETUP_ID);
    http.expectOne(URL).flush(readySetup({ readiness }));
    await harness.navigateByUrl(`/setups/${SETUP_ID}/readiness`, ReadinessStep);
    await settle();
    el = harness.routeNativeElement as HTMLElement;
  }

  async function settle() {
    await new Promise((resolve) => setTimeout(resolve));
    await harness.fixture.whenStable();
    harness.detectChanges();
  }

  function text(node: Element | null): string {
    return (node?.textContent ?? '').replace(/\s+/g, ' ').trim();
  }

  function group(name: string): HTMLElement | null {
    return el.querySelector<HTMLElement>(`[data-findings="${name}"]`);
  }

  function links(root: ParentNode | null): HTMLAnchorElement[] {
    return [...(root?.querySelectorAll('a') ?? [])];
  }

  it('REQ-SI-086: a complete setup is shown as ready, without lists', async () => {
    await open({ ready: true, findings: [] });
    expect(text(el.querySelector('[data-verdict]'))).toContain('Ready for simulation');
    expect(group('blocking')).toBeNull();
    expect(group('warning')).toBeNull();
  });

  it('REQ-SI-086: findings are grouped by severity, blocking first', async () => {
    await open({ ready: false, findings: [NO_MATERIAL, NO_FIXATION, NO_CONTACTS, UNUSED] });
    expect(text(el.querySelector('[data-verdict]'))).toContain('Not ready');
    expect(text(el.querySelector('[data-verdict]'))).toContain('2 to fix');

    const groups = [...el.querySelectorAll('[data-findings]')];
    expect(groups.map((g) => g.getAttribute('data-findings'))).toEqual(['blocking', 'warning']);
    expect(text(group('blocking')!.querySelector('h3'))).toBe('To fix (2)');
    expect(text(group('warning')!.querySelector('h3'))).toBe('Worth a second look (2)');
    expect(links(group('blocking')).map((a) => text(a.querySelector('[data-message]')))).toEqual([
      NO_MATERIAL.message,
      NO_FIXATION.message,
    ]);
    expect(links(group('warning')).map((a) => text(a.querySelector('[data-message]')))).toEqual([
      NO_CONTACTS.message,
      UNUSED.message,
    ]);
    // Each finding says where it is fixed.
    expect(text(links(group('blocking'))[0])).toContain('Materials');
    expect(text(links(group('warning'))[0])).toContain('Interactions');
  });

  it('REQ-SI-083: warnings alone leave the setup ready and are still listed', async () => {
    await open({ ready: true, findings: [NO_CONTACTS] });
    expect(text(el.querySelector('[data-verdict]'))).toContain('Ready for simulation');
    expect(group('blocking')).toBeNull();
    expect(links(group('warning')).length).toBe(1);
  });

  function mainAction(): HTMLAnchorElement | null {
    return el.querySelector<HTMLAnchorElement>('a[data-main-action]');
  }

  it('REQ-SI-101: a ready setup offers one main action, back to the list of setups', async () => {
    await open({ ready: true, findings: [NO_CONTACTS] });
    expect(el.querySelectorAll('[data-main-action]').length).toBe(1);
    expect([text(mainAction()), mainAction()?.getAttribute('href')]).toEqual([
      'Back to setups',
      '/setups',
    ]);
  });

  it('REQ-SI-102: a setup that is not ready offers the first blocking finding as the main action', async () => {
    await open({ ready: false, findings: [NO_MATERIAL, NO_FIXATION, UNUSED] });
    expect(el.querySelectorAll('[data-main-action]').length).toBe(1);
    expect(text(mainAction())).toBe('Fix: Materials');
    expect(mainAction()?.getAttribute('href')).toBe(`/setups/${SETUP_ID}/materials`);
    mainAction()?.click();
    await settle();
    expect(TestBed.inject(Router).url).toBe(`/setups/${SETUP_ID}/materials`);
    expect(store.selectedPartId()).toBe(PARTS[2].part_id);
  });

  it('REQ-SI-087: selecting a finding opens its step and selects its part', async () => {
    await open({ ready: false, findings: [NO_MATERIAL, NO_FIXATION] });
    const [material] = links(group('blocking'));
    expect(material.getAttribute('href')).toBe(`/setups/${SETUP_ID}/materials`);
    material.click();
    await settle();
    expect(TestBed.inject(Router).url).toBe(`/setups/${SETUP_ID}/materials`);
    expect(store.selectedPartId()).toBe(PARTS[2].part_id);
  });

  it('REQ-SI-073, REQ-SI-087: a part smaller than the smallest mesh size is a warning that opens Mesh', async () => {
    await open({ ready: true, findings: [TOO_SMALL] });
    expect(text(el.querySelector('[data-verdict]'))).toContain('Ready for simulation');
    const [link] = links(group('warning'));
    expect(text(link)).toContain('Assembly.3 is smaller than 0.01 mm');
    expect(link.getAttribute('href')).toBe(`/setups/${SETUP_ID}/mesh`);
    link.click();
    await settle();
    expect(TestBed.inject(Router).url).toBe(`/setups/${SETUP_ID}/mesh`);
    expect(store.selectedPartId()).toBe(PARTS[2].part_id);
  });

  it('REQ-SI-087: a finding about a contact opens Interactions and selects that contact', async () => {
    const contacts = [1, 2].map((n) => ({
      contact_id: `cccccccc-0000-4000-8000-00000000000${n}`,
      part_a_id: PARTS[2].part_id,
      part_b_id: PARTS[n - 1].part_id,
      friction_coefficient: n === 2 ? 1.5 : 0.05,
      warnings: [],
    }));
    const high: Finding = {
      code: 'friction_high',
      severity: 'warning',
      message:
        'The contact between Assembly.2 and Assembly.3 has a coefficient of friction of 1.5.',
      step: 'interactions',
      part_id: null,
      contact_id: contacts[1].contact_id,
    };
    store.load(SETUP_ID);
    http
      .expectOne(URL)
      .flush(readySetup({ contacts, readiness: { ready: true, findings: [high] } }));
    await harness.navigateByUrl(`/setups/${SETUP_ID}/readiness`, ReadinessStep);
    await settle();
    el = harness.routeNativeElement as HTMLElement;

    links(group('warning'))[0].click();
    await settle();
    expect(TestBed.inject(Router).url).toBe(`/setups/${SETUP_ID}/interactions`);
    expect(store.selectedContactId()).toBe(contacts[1].contact_id);
    expect(store.selectedPartId()).toBe(PARTS[1].part_id); // the first of the two in part order
  });

  it('REQ-SI-087: a finding without a part opens its step and keeps the selection', async () => {
    await open({ ready: false, findings: [NO_MATERIAL, NO_FIXATION] });
    store.select(PARTS[1].part_id);
    links(group('blocking'))[1].click();
    await settle();
    expect(TestBed.inject(Router).url).toBe(`/setups/${SETUP_ID}/loads`);
    expect(store.selectedPartId()).toBe(PARTS[1].part_id);
  });

  it('REQ-SI-086: the report follows the setup when it is read again', async () => {
    await open({ ready: false, findings: [NO_MATERIAL] });
    store.refresh();
    http.expectOne(URL).flush(readySetup({ readiness: { ready: true, findings: [] } }));
    await settle();
    expect(text(el.querySelector('[data-verdict]'))).toContain('Ready for simulation');
    expect(group('blocking')).toBeNull();
  });
});
