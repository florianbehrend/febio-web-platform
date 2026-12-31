import { TestBed } from '@angular/core/testing';
import { Component } from '@angular/core';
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
import {
  MATERIALS_TEAM,
  NOT_MINE,
  O_RING_TEAM,
  SETUP_ID,
  STALE_PROBLEM,
  emptySetup,
} from '../testing/setup-fixtures';
import { SetupList } from './setup-list';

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
  version: 1,
  last_changed_by: 'Anna Example',
  last_changed_at: '2026-12-03T10:00:00Z',
  owner_display_name: 'Anna Example',
  owner_is_active: true,
  owned_by_me: true,
  may_change: true,
  may_delete: true,
  may_share: true,
  shared_with: [],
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

  afterEach(() => {
    http.verify();
    // A dialog or menu a test left open must not reach the next test.
    document.querySelector('.cdk-overlay-container')?.replaceChildren();
  });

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

  it('REQ-SI-006: duplicating calls the endpoint without asking and opens the copy', async () => {
    await open([SUMMARY]);
    button(el, 'Duplicate O-ring seal').click();
    const request = await sent(`/api/v1/setups/${SETUP_ID}/duplicate`);
    expect(document.querySelector('mat-dialog-container')).toBeNull();
    // No name is sent: the API names the copy, as it does for a copied material.
    expect([request.request.method, request.request.body]).toEqual(['POST', {}]);
    request.flush(emptySetup({ setup_id: OTHER.setup_id, name: 'O-ring seal copy' }));
    await settle();
    expect(TestBed.inject(Router).url).toBe(`/setups/${OTHER.setup_id}`);
  });

  it('REQ-SI-008: a refused duplication is explained above the list', async () => {
    await open([SUMMARY]);
    button(el, 'Duplicate O-ring seal').click();
    (await sent(`/api/v1/setups/${SETUP_ID}/duplicate`)).flush(
      { status: 409, detail: 'The geometry of this setup is still being processed.' },
      { status: 409, statusText: 'Conflict' },
    );
    await settle();
    expect(el.querySelector('[role="alert"]')?.textContent).toContain('still being processed');
    expect(TestBed.inject(Router).url).toBe('/setups');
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

  describe('ownership (spec 006)', () => {
    const ANNAS: ApiSchemas['SetupSummary'] = {
      ...SUMMARY,
      setup_id: '44444444-4444-4444-8444-444444444444',
      name: "Anna's demo",
      ...NOT_MINE,
      may_change: false,
    };
    const UNOWNED: ApiSchemas['SetupSummary'] = {
      ...SUMMARY,
      setup_id: '55555555-5555-4555-8555-555555555555',
      name: 'Old setup',
      owner_display_name: null,
      owner_is_active: null,
      ...NOT_MINE,
      may_change: false,
    };
    const MINE: ApiSchemas['SetupSummary'] = { ...SUMMARY, owner_display_name: 'Bert Example' };

    function names(): string[] {
      return [...el.querySelectorAll('tbody th a')].map((a) => a.textContent?.trim() ?? '');
    }

    function row(name: string): HTMLElement {
      const found = [...el.querySelectorAll<HTMLElement>('tbody tr')].find(
        (candidate) => candidate.querySelector('th a')?.textContent?.trim() === name,
      );
      if (!found) {
        throw new Error(`no row "${name}"`);
      }
      return found;
    }

    function toggle(): HTMLButtonElement {
      return el.querySelector('mat-slide-toggle button') as HTMLButtonElement;
    }

    it('REQ-OW-032: shows the owner of every setup, or that it has no owner', async () => {
      await open([MINE, UNOWNED]);
      expect(el.querySelector('thead')?.textContent).toContain('Owner');
      expect(row('O-ring seal').textContent).toContain('Bert Example');
      expect(row('Old setup').textContent).toContain('no owner');
    });

    it("REQ-OW-035: by default shows the user's own and unowned setups; the switch shows all", async () => {
      await open([MINE, ANNAS, UNOWNED]);
      expect(names()).toEqual(['O-ring seal', 'Old setup']);
      expect(el.querySelector('mat-slide-toggle')?.textContent).toContain("Show everyone's");
      expect(toggle().getAttribute('aria-checked')).toBe('false');
      // Named by aria-label, not aria-labelledby: the latter crashes axe in Firefox (#70).
      expect(toggle().getAttribute('aria-label')).toBe("Show everyone's");
      expect(toggle().getAttribute('aria-labelledby')).toBeNull();

      toggle().click();
      await settle();
      expect(names()).toEqual(['O-ring seal', "Anna's demo", 'Old setup']);
      expect(row("Anna's demo").textContent).toContain('Anna Example');
    });

    it('REQ-OW-032: rename and delete only for setups the user may change; duplicate always', async () => {
      await open([MINE, ANNAS]);
      toggle().click();
      await settle();
      const labels = (name: string) =>
        [...row(name).querySelectorAll('button')].map((b) => b.getAttribute('aria-label'));
      expect(labels('O-ring seal')).toEqual([
        'Rename O-ring seal',
        'Duplicate O-ring seal',
        'Share O-ring seal',
        'Delete O-ring seal',
      ]);
      expect(labels("Anna's demo")).toEqual(["Duplicate Anna's demo"]);
    });

    it('REQ-OW-036: without own setups the page says so and points to New setup and the switch', async () => {
      await open([ANNAS, UNOWNED]);
      const note = el.querySelector('[data-no-own-items]');
      expect(note?.textContent).toContain('You have no setups of your own yet');
      expect(note?.textContent).toContain('New setup');
      expect(note?.textContent).toContain("Show everyone's");
      expect(names()).toEqual(['Old setup']);
    });

    it('REQ-OW-034: a refused delete shows the reason and reads the list again', async () => {
      await open([MINE]);
      button(el, 'Delete O-ring seal').click();
      await settle();
      button(overlay(), 'Delete').click();
      (await sent(`/api/v1/setups/${SETUP_ID}`)).flush(
        { status: 403, title: 'Forbidden', detail: 'Only the owner of this setup can change it.' },
        { status: 403, statusText: 'Forbidden' },
      );
      (await sent('/api/v1/setups')).flush([{ ...MINE, may_change: false }]);
      await settle();
      expect(el.querySelector('.message')?.textContent).toContain(
        'Only the owner of this setup can change it.',
      );
    });
  });

  describe('shared setups (spec 011)', () => {
    /** Anna's setup as Bert, a member of the O-ring team, sees it. */
    const SHARED: ApiSchemas['SetupSummary'] = {
      ...SUMMARY,
      ...NOT_MINE,
      setup_id: '77777777-7777-4777-8777-777777777777',
      name: 'Shared demo',
      shared_with: [MATERIALS_TEAM, O_RING_TEAM],
    };
    const MINE: ApiSchemas['SetupSummary'] = { ...SUMMARY, owner_display_name: 'Bert Example' };

    function rows(): string[] {
      return [...el.querySelectorAll('tbody tr')].map((row) =>
        (row.textContent ?? '').replace(/\s+/g, ' '),
      );
    }

    it('REQ-GR-070: with "Show everyone\'s" off the list shows shared setups', async () => {
      await open([MINE, SHARED, { ...SHARED, name: 'Not shared', may_change: false }]);
      expect(rows().length).toBe(2);
      expect(rows()[1]).toContain('Shared demo');
      expect(el.querySelector('[data-no-own-items]')).toBeNull();
    });

    it('REQ-GR-070: a shared setup is not an own one', async () => {
      await open([SHARED]);
      expect(rows().length).toBe(1);
      expect(el.querySelector('[data-no-own-items]')?.textContent).toContain(
        'You have no setups of your own yet',
      );
    });

    it('REQ-GR-071: a shared row shows the owner and the groups', async () => {
      await open([MINE, SHARED]);
      expect(rows()[1]).toContain('Anna Example');
      expect(rows()[1]).toContain('Shared with: Materials team, O-ring team');
      expect(rows()[0]).not.toContain('Shared with');
    });

    it('REQ-GR-072: delete and share only when allowed', async () => {
      await open([SHARED]);
      const labels = [...el.querySelectorAll('tbody button')].map((b) =>
        b.getAttribute('aria-label'),
      );
      expect(labels).toEqual(['Rename Shared demo', 'Duplicate Shared demo']);
    });

    it('REQ-GR-073: Share opens the dialog; the list is read again after saving', async () => {
      await open([MINE]);
      button(el, 'Share O-ring seal').click();
      await settle();
      (await sent('/api/v1/groups')).flush([
        { ...O_RING_TEAM, member_count: 2, i_am_member: true, i_am_manager: false },
      ]);
      await settle();
      expect(overlay().querySelector('h2')?.textContent).toContain('Share “O-ring seal”');
      overlay().querySelector<HTMLInputElement>('input[type="checkbox"]')?.click();
      button(overlay(), 'Save').click();
      const request = await sent(`/api/v1/setups/${SETUP_ID}/shares/${O_RING_TEAM.id}`);
      expect(request.request.method).toBe('PUT');
      request.flush(null, { status: 204, statusText: 'No Content' });
      await settle();
      (await sent('/api/v1/setups')).flush([{ ...MINE, shared_with: [O_RING_TEAM] }]);
      await settle();
      expect(rows()[0]).toContain('Shared with: O-ring team');
      expect(overlay().querySelector('mat-dialog-container')).toBeNull();
    });
  });

  describe('a setup that was changed in the meantime (REQ-GR-075)', () => {
    const REFUSED = { status: 412, statusText: 'Precondition Failed' };

    it('REQ-GR-075: a refused rename keeps the typed name until the user discards it', async () => {
      await open([{ ...SUMMARY, version: 7 }]);
      button(el, 'Rename O-ring seal').click();
      await settle();
      await typeName('Seal final');
      button(overlay(), 'Rename').click();
      const request = await sent(`/api/v1/setups/${SETUP_ID}`);
      expect(request.request.headers.get('If-Match')).toBe('"7"');
      request.flush(STALE_PROBLEM, REFUSED);
      await settle();
      const banner = overlay().querySelector('app-stale-version-banner [role="alert"]');
      expect(banner?.textContent).toContain('Bert Example changed this setup');
      expect(document.activeElement).toBe(banner);
      expect((overlay().querySelector('input') as HTMLInputElement).value).toBe('Seal final');

      button(overlay(), 'Discard my changes and reload').click();
      (await sent('/api/v1/setups')).flush([{ ...SUMMARY, name: 'By Bert', version: 8 }]);
      await settle();
      expect(overlay().querySelector('app-name-dialog')).toBeNull();
      expect(el.querySelector('tbody tr')?.textContent).toContain('By Bert');
    });

    it('REQ-GR-083: a delete right after a rename names the version the rename made', async () => {
      await open([{ ...SUMMARY, version: 7 }]);
      button(el, 'Rename O-ring seal').click();
      await settle();
      await typeName('Seal final');
      button(overlay(), 'Rename').click();
      (await sent(`/api/v1/setups/${SETUP_ID}`)).flush(
        emptySetup({ name: 'Seal final', version: 8 }),
        { headers: { ETag: '"8"' } },
      );
      const list = await sent('/api/v1/setups'); // not answered yet
      await settle();
      button(el, 'Delete Seal final').click();
      await settle();
      button(overlay(), 'Delete').click();
      const request = await sent(`/api/v1/setups/${SETUP_ID}`);
      expect(request.request.headers.get('If-Match')).toBe('"8"');
      request.flush(null, { status: 204, statusText: 'No Content' });
      (await sent('/api/v1/setups')).flush([]);
      list.flush([{ ...SUMMARY, name: 'Seal final', version: 8 }]); // late: out of date
      await settle();
      expect(el.querySelector('tbody tr')).toBeNull();
    });

    it('REQ-GR-083: a rename after a lost answer reads the version first', async () => {
      const loaded = TestBed.inject(AuthService).loadSession();
      http.expectOne('/api/v1/auth/session').flush({
        account: { sign_in_name: 'anna@example.com', display_name: 'Anna Example' },
      });
      await loaded;
      await open([{ ...SUMMARY, version: 7 }]);
      button(el, 'Rename O-ring seal').click();
      await settle();
      await typeName('Seal final');
      button(overlay(), 'Rename').click();
      (await sent(`/api/v1/setups/${SETUP_ID}`)).flush({}, { status: 502, statusText: 'Bad' });
      await settle();
      button(overlay(), 'Rename').click();
      const read = await sent(`/api/v1/setups/${SETUP_ID}`);
      expect(read.request.method).toBe('GET');
      read.flush(emptySetup({ version: 8, last_changed_by: 'Anna Example' }));
      const retry = await sent(`/api/v1/setups/${SETUP_ID}`);
      expect(retry.request.headers.get('If-Match')).toBe('"8"');
      retry.flush(emptySetup({ name: 'Seal final', version: 9 }), { headers: { ETag: '"9"' } });
      (await sent('/api/v1/setups')).flush([{ ...SUMMARY, name: 'Seal final', version: 9 }]);
      await settle();
    });

    it('REQ-GR-075: a refused delete says who changed the setup and reads the list again', async () => {
      await open([{ ...SUMMARY, version: 7 }]);
      button(el, 'Delete O-ring seal').click();
      await settle();
      button(overlay(), 'Delete').click();
      const request = await sent(`/api/v1/setups/${SETUP_ID}`);
      expect(request.request.headers.get('If-Match')).toBe('"7"');
      request.flush(STALE_PROBLEM, REFUSED);
      (await sent('/api/v1/setups')).flush([{ ...SUMMARY, version: 8 }]);
      await settle();
      expect(el.querySelector('.message')?.textContent).toMatch(
        /Bert Example changed this setup .*Your change was not saved\./,
      );
    });
  });

  describe('transfer of ownership (spec 013)', () => {
    const EMRES: ApiSchemas['SetupSummary'] = {
      ...SUMMARY,
      setup_id: '66666666-6666-4666-8666-666666666666',
      name: "Emre's seal",
      owner_display_name: EMRE.display_name,
      owner_is_active: false,
      ...NOT_MINE,
      may_change: false,
    };
    const UNOWNED: ApiSchemas['SetupSummary'] = {
      ...SUMMARY,
      setup_id: '55555555-5555-4555-8555-555555555555',
      name: 'Old setup',
      owner_display_name: null,
      owner_is_active: null,
      ...NOT_MINE,
      may_change: false,
    };
    const ANNAS: ApiSchemas['SetupSummary'] = {
      ...SUMMARY,
      name: "Anna's demo",
      ...NOT_MINE,
      may_change: false,
    };
    const ALL = [EMRES, UNOWNED, ANNAS];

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

    function row(name: string): HTMLElement {
      return [...el.querySelectorAll<HTMLElement>('tbody tr')].find(
        (candidate) => candidate.querySelector('th a')?.textContent?.trim() === name,
      )!;
    }

    function moreActions(name: string): HTMLButtonElement | null {
      return row(name).querySelector<HTMLButtonElement>(
        `button[aria-label="More actions for ${name}"]`,
      );
    }

    function menuItems(): string[] {
      return [...overlay().querySelectorAll('[role="menuitem"]')].map(
        (item) => item.textContent?.trim() ?? '',
      );
    }

    it('REQ-AD-086: "Transfer ownership…" is offered only to an administrator and only for a setup whose owner is deactivated or missing', async () => {
      await asAdministrator();
      await openAll();
      for (const name of ["Emre's seal", 'Old setup']) {
        moreActions(name)!.click();
        await settle();
        expect(menuItems()).toEqual(['Transfer ownership…']);
        overlay().querySelector<HTMLElement>('.cdk-overlay-backdrop')!.click();
        await settle();
      }
      // The owner of this one is active (REQ-AD-036).
      expect(moreActions("Anna's demo")).toBeNull();
    });

    it('REQ-AD-086: a user without the role is not offered the transfer', async () => {
      await openAll();
      expect(el.querySelectorAll('tbody tr').length).toBe(3);
      expect(el.querySelector('button[aria-label^="More actions"]')).toBeNull();
    });

    it('REQ-AD-086: the entry opens the transfer for that one setup and the list is read again', async () => {
      await asAdministrator();
      await openAll();
      moreActions("Emre's seal")!.click();
      await settle();
      overlay().querySelector<HTMLElement>('[role="menuitem"]')!.click();
      (await sent('/api/v1/admin/accounts')).flush([ANNA, CARLA, EMRE]);
      await settle();

      const dialog = overlay().querySelector('mat-dialog-container') as HTMLElement;
      expect(dialog.textContent).toContain('Setup "Emre\'s seal"');
      // One item: there is nothing to choose between setups and materials.
      expect(dialog.querySelector('mat-radio-group')).toBeNull();
      dialog.querySelector<HTMLElement>('mat-select')!.click();
      await settle();
      const options = [...overlay().querySelectorAll<HTMLElement>('mat-option')];
      // Without the administrator's own account and the deactivated one (REQ-AD-035).
      expect(options.map((option) => option.textContent?.trim())).toEqual([
        'Anna Example (anna@example.com)',
      ]);
      options[0].click();
      await settle();

      const selection = {
        source: { kind: 'item', item_kind: 'setup', item_id: EMRES.setup_id },
        only: null,
        to_account_id: ANNA.account_id,
      };
      button(dialog, 'Continue').click();
      const preview = await sent('/api/v1/admin/ownership/transfers/preview');
      expect(preview.request.body).toEqual(selection);
      preview.flush({ setups: 1, materials: 0 });
      await settle();
      expect(dialog.querySelector('[role="status"]')?.textContent?.trim()).toBe(
        '1 setup and 0 materials will get the owner Anna Example.',
      );

      button(dialog, 'Transfer').click();
      const transfer = await sent('/api/v1/admin/ownership/transfers');
      expect(transfer.request.body).toEqual(selection);
      transfer.flush({ setups: 1, materials: 0 });
      (await sent('/api/v1/setups')).flush([
        { ...EMRES, owner_display_name: ANNA.display_name, owner_is_active: true },
        UNOWNED,
        ANNAS,
      ]);
      await settle();
      expect(dialog.querySelector('[role="status"]')?.textContent?.trim()).toBe(
        'Transferred 1 setup and 0 materials.',
      );
      button(dialog, 'Close').click();
      await settle();

      expect(row("Emre's seal").textContent).toContain('Anna Example');
      expect(moreActions("Emre's seal")).toBeNull();
      // The menu is gone with the transfer, so the focus goes to the heading of the page.
      expect(document.activeElement).toBe(el.querySelector('h1'));
    });
  });
});
