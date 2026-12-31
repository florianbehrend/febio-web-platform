import { Component } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { MATERIAL_ANIMATIONS } from '@angular/material/core';
import { Router, provideRouter } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import type { ApiSchemas } from '../../core/api/api-client';
import { NOT_MINE, O_RING_TEAM, SETUP_ID } from '../setups/testing/setup-fixtures';
import { GroupPage } from './group-page';
import { ANNA, BERT, asManager, asMember, asOutsider, member } from './testing/group-fixtures';
import {
  NO_CONTENT,
  button,
  buttonNames,
  choices,
  choose,
  overlay,
  refused,
  sent,
  text,
  type,
} from './testing/screen';

@Component({ template: '' })
class Blank {}

type Setup = ApiSchemas['SetupSummary'];

const URL = `/api/v1/groups/${O_RING_TEAM.id}`;
const LAST_MANAGER = 'Name another manager first, or delete the group.';

function setup(name: string, change: Partial<Setup> = {}): Setup {
  return {
    setup_id: `11111111-1111-4111-8111-${name.length.toString().padStart(12, '0')}`,
    name,
    part_count: 3,
    ready: false,
    geometry_filename: null,
    created_at: '2026-12-03T10:00:00Z',
    updated_at: '2026-12-03T10:00:00Z',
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
    ...change,
  };
}

const ANNAS = setup('O-ring demo', { setup_id: SETUP_ID, shared_with: [O_RING_TEAM] });
const BERTS = setup('Gasket', {
  ...NOT_MINE,
  owner_display_name: 'Bert Example',
  shared_with: [O_RING_TEAM],
});
const PRIVATE = setup('Private one');

describe('GroupPage', () => {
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
          { path: 'groups/:groupId', component: GroupPage },
          { path: '**', component: Blank },
        ]),
      ],
    });
    http = TestBed.inject(HttpTestingController);
    harness = await RouterTestingHarness.create();
  });

  afterEach(() => {
    http.verify();
    document.querySelector('.cdk-overlay-container')?.replaceChildren();
  });

  async function settle() {
    await new Promise((resolve) => setTimeout(resolve));
    await harness.fixture.whenStable();
    harness.detectChanges();
  }

  /** Answers what the page reads: the group and the setups. */
  async function read(group: ApiSchemas['GroupDetail'], setups: Setup[]) {
    (await sent(http, URL)).flush(group);
    (await sent(http, '/api/v1/setups')).flush(setups);
    await settle();
  }

  async function open(group: ApiSchemas['GroupDetail'], setups: Setup[] = []) {
    const opened = harness.navigateByUrl(`/groups/${O_RING_TEAM.id}`, GroupPage);
    await read(group, setups);
    await opened;
    el = harness.routeNativeElement as HTMLElement;
  }

  function memberRow(name: string): HTMLElement {
    const row = [...el.querySelectorAll<HTMLElement>('[data-members] tbody tr')].find((tr) =>
      text(tr).startsWith(name),
    );
    if (!row) {
      throw new Error(`no member ${name}`);
    }
    return row;
  }

  function alert(): string {
    return text(el.querySelector('[role="alert"]'));
  }

  it('REQ-GR-078: managers see manager actions, members see Leave group', async () => {
    await open(asManager());
    expect(text(el.querySelector('h1'))).toBe('O-ring team');
    expect(buttonNames(el.querySelector('header') as HTMLElement)).toEqual([
      'Rename',
      'Leave group',
      'Delete group',
    ]);
    expect(buttonNames(el)).toContain('Add member');
    expect(text(memberRow('Anna Example'))).toContain('Manager');
    expect(text(memberRow('Emil Example'))).toContain('Deactivated');
    expect(buttonNames(memberRow('Anna Example'))).toEqual(['Remove as manager: Anna Example']);
    expect(buttonNames(memberRow('Bert Example'))).toEqual([
      'Make manager: Bert Example',
      'Remove from group: Bert Example',
    ]);
  });

  it('REQ-GR-078: a member only leaves the group and shares with it', async () => {
    await open(asMember(), [{ ...ANNAS, ...NOT_MINE }]);
    expect(buttonNames(el)).toEqual(['Leave group', 'Share with this group']);
  });

  it('REQ-GR-010: someone who is not in the group sees it without actions', async () => {
    await open(asOutsider(), [{ ...ANNAS, ...NOT_MINE, may_change: false }]);
    expect(buttonNames(el)).toEqual([]);
    expect(text(el.querySelector('[data-shared]'))).toContain('O-ring demo');
  });

  it('REQ-GR-078: a manager makes a member manager and removes one', async () => {
    await open(asManager());
    button(el, 'Make manager: Bert Example').click();
    const made = await sent(http, `${URL}/members/${BERT.account_id}`);
    expect([made.request.method, made.request.body]).toEqual(['PATCH', { manager: true }]);
    made.flush(asManager());
    const two = asManager({
      members: [
        { ...ANNA, me: true },
        { ...BERT, manager: true },
      ],
    });
    await read(two, []);
    expect(text(memberRow('Bert Example'))).toContain('Manager');

    button(el, 'Remove from group: Bert Example').click();
    const removed = await sent(http, `${URL}/members/${BERT.account_id}`);
    expect(removed.request.method).toBe('DELETE');
    removed.flush(null, NO_CONTENT);
    await read(asManager({ members: [{ ...ANNA, me: true }] }), []);
    expect(el.querySelectorAll('[data-members] tbody tr').length).toBe(1);
    // The button that had the focus is gone.
    expect(document.activeElement).toBe(el.querySelector('h1'));
  });

  it('REQ-GR-007: the last manager leaving shows the message', async () => {
    await open(asManager());
    button(el, 'Leave group').click();
    await settle();
    button(overlay(), 'Leave group').click();
    (await sent(http, `${URL}/members/${ANNA.account_id}`)).flush(...refused(409, LAST_MANAGER));
    await read(asManager(), []);
    expect(alert()).toBe(LAST_MANAGER);
  });

  it('REQ-GR-006: after leaving, the page shows the group without actions', async () => {
    await open(asMember());
    button(el, 'Leave group').click();
    await settle();
    button(overlay(), 'Leave group').click();
    (await sent(http, `${URL}/members/${BERT.account_id}`)).flush(null, NO_CONTENT);
    await read(asOutsider(), []);
    expect(buttonNames(el)).toEqual([]);
  });

  it('REQ-GR-079: deleting a group states how many items lose the sharing', async () => {
    await open(asManager(), [ANNAS]);
    button(el, 'Delete group').click();
    // Read again, so that the number is the one of now.
    (await sent(http, '/api/v1/setups')).flush([ANNAS, BERTS, PRIVATE]);
    await settle();
    expect(text(overlay().querySelector('h2'))).toBe('Delete “O-ring team”?');
    expect(text(overlay().querySelector('p'))).toBe(
      '2 setups will no longer be shared with it. The items themselves are not deleted.',
    );
    button(overlay(), 'Delete').click();
    const request = await sent(http, URL);
    expect(request.request.method).toBe('DELETE');
    request.flush(null, NO_CONTENT);
    await vi.waitFor(() => expect(TestBed.inject(Router).url).toBe('/groups'));
  });

  it('REQ-GR-079: Cancel deletes nothing', async () => {
    await open(asManager(), []);
    button(el, 'Delete group').click();
    (await sent(http, '/api/v1/setups')).flush([]);
    await settle();
    expect(text(overlay().querySelector('p'))).toContain('0 setups will no longer be shared');
    button(overlay(), 'Cancel').click();
    await settle();
  });

  it('REQ-GR-004: a manager renames the group', async () => {
    await open(asManager());
    button(el, 'Rename').click();
    await settle();
    type(overlay(), 'Seal team');
    button(overlay(), 'Rename').click();
    const request = await sent(http, URL);
    expect([request.request.method, request.request.body]).toEqual([
      'PATCH',
      { name: 'Seal team' },
    ]);
    request.flush(asManager({ name: 'Seal team' }));
    await read(asManager({ name: 'Seal team' }), []);
    expect(text(el.querySelector('h1'))).toBe('Seal team');
  });

  it('REQ-GR-081: the add-member list holds only active accounts not yet in the group', async () => {
    await open(asManager());
    button(el, 'Add member').click();
    const [clara, dora] = [member('Clara'), member('Dora')];
    // `listAccounts` holds only active accounts.
    (await sent(http, '/api/v1/accounts')).flush(
      [ANNA, BERT, clara, dora].map(({ account_id, display_name }) => ({
        id: account_id,
        display_name,
      })),
    );
    await settle();
    expect(choices(overlay())).toEqual(['Clara Example', 'Dora Example']);

    type(overlay(), 'dor');
    await settle();
    expect(choices(overlay())).toEqual(['Dora Example']);
    choose(overlay(), 'Dora Example');
    button(overlay(), 'Add').click();
    const request = await sent(http, `${URL}/members/${dora.account_id}`);
    expect(request.request.method).toBe('PUT');
    request.flush(asManager());
    await read(asManager({ members: [{ ...ANNA, me: true }, dora] }), []);
    expect(text(memberRow('Dora Example'))).toContain('Dora Example');
  });

  it('REQ-GR-080: Share with this group lists only own setups not yet shared', async () => {
    await open(asManager(), [ANNAS, BERTS, PRIVATE]);
    button(el, 'Share with this group').click();
    const theirs = setup('Not mine', { ...NOT_MINE, may_change: false });
    const second = setup('Second one here');
    (await sent(http, '/api/v1/setups')).flush([ANNAS, BERTS, PRIVATE, theirs, second]);
    await settle();
    expect(choices(overlay())).toEqual(['Private one', 'Second one here']);

    button(overlay(), 'Share selected').click();
    await settle();
    expect(text(overlay().querySelector('[role="alert"]'))).toBe('Choose at least one.');

    // What is chosen stays chosen while the search hides it.
    choose(overlay(), 'Private one');
    type(overlay(), 'second');
    await settle();
    choose(overlay(), 'Second one here');
    await settle();
    expect(text(overlay().querySelector('[role="status"]'))).toBe('2 selected');
    button(overlay(), 'Share selected').click();
    for (const { setup_id } of [PRIVATE, second]) {
      const request = await sent(http, `/api/v1/setups/${setup_id}/shares/${O_RING_TEAM.id}`);
      expect(request.request.method).toBe('PUT');
      request.flush(null, NO_CONTENT);
    }
    await read(asManager(), [ANNAS, BERTS, { ...PRIVATE, shared_with: [O_RING_TEAM] }]);
    expect(text(el.querySelector('[data-shared]'))).toContain('Private one');
  });

  it('REQ-GR-080: without own setups the dialog says so', async () => {
    await open(asMember());
    button(el, 'Share with this group').click();
    (await sent(http, '/api/v1/setups')).flush([{ ...ANNAS, ...NOT_MINE }]);
    await settle();
    expect(text(overlay())).toContain('You own no setups yet.');
    expect(buttonNames(overlay())).toEqual(['Close']);
  });

  it('REQ-GR-078: managers and owners stop the sharing of a setup', async () => {
    await open(asManager(), [ANNAS, BERTS]);
    expect(buttonNames(el.querySelector('[data-shared]') as HTMLElement)).toEqual([
      'Share with this group',
      'Stop sharing: O-ring demo',
      'Stop sharing: Gasket',
    ]);
    button(el, 'Stop sharing: Gasket').click();
    const request = await sent(http, `/api/v1/setups/${BERTS.setup_id}/shares/${O_RING_TEAM.id}`);
    expect(request.request.method).toBe('DELETE');
    request.flush(null, NO_CONTENT);
    await read(asManager(), [ANNAS]);
    expect(text(el.querySelector('[data-shared]'))).not.toContain('Gasket');
  });

  it('REQ-GR-078: a member stops only the sharing of an own setup', async () => {
    await open(asMember(), [
      { ...ANNAS, ...NOT_MINE },
      { ...BERTS, owned_by_me: true, may_share: true },
    ]);
    expect(buttonNames(el.querySelector('[data-shared] table') as HTMLElement)).toEqual([
      'Stop sharing: Gasket',
    ]);
  });

  it('shows the not-found view for a group that does not exist', async () => {
    const opened = harness.navigateByUrl(`/groups/${O_RING_TEAM.id}`, GroupPage);
    (await sent(http, URL)).flush(...refused(404, 'No such group.'));
    http.match('/api/v1/setups'); // given up with the group
    await opened;
    await settle();
    expect(harness.routeNativeElement?.querySelector('app-not-found')).not.toBeNull();
  });

  it('says when the group could not be loaded and tries again', async () => {
    const opened = harness.navigateByUrl(`/groups/${O_RING_TEAM.id}`, GroupPage);
    (await sent(http, URL)).flush(...refused(500, ''));
    http.match('/api/v1/setups'); // given up with the group
    await opened;
    await settle();
    el = harness.routeNativeElement as HTMLElement;
    expect(alert()).toContain('The group could not be loaded.');
    button(el, 'Try again').click();
    await read(asManager(), []);
    expect(text(el.querySelector('h1'))).toBe('O-ring team');
  });
});
