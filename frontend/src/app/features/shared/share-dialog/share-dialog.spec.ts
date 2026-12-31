import { TestBed } from '@angular/core/testing';
import { ApplicationRef } from '@angular/core';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { MATERIAL_ANIMATIONS } from '@angular/material/core';
import { MatDialog } from '@angular/material/dialog';
import { provideRouter } from '@angular/router';
import { ApiClient } from '../../../core/api/api-client';
import type { ApiSchemas } from '../../../core/api/api-client';
import { groupSummary } from '../../groups/testing/group-fixtures';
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
} from '../../groups/testing/screen';
import { MATERIALS_TEAM, O_RING_TEAM, SETUP_ID } from '../../setups/testing/setup-fixtures';
import { askShare } from './share-dialog';

const MINE = { i_am_member: true };
const GROUPS = [
  groupSummary(MATERIALS_TEAM.id, MATERIALS_TEAM.name, 2, MINE),
  groupSummary(O_RING_TEAM.id, O_RING_TEAM.name, 3, MINE),
  groupSummary('99999999-0000-4000-8000-000000000003', 'Someone else', 4),
];

function sharePath(group: ApiSchemas['GroupRef']): string {
  return `/api/v1/setups/${SETUP_ID}/shares/${group.id}`;
}

describe('ShareDialog', () => {
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        provideRouter([]),
        { provide: MATERIAL_ANIMATIONS, useValue: { animationsDisabled: true } },
      ],
    });
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
    document.querySelector('.cdk-overlay-container')?.replaceChildren();
  });

  async function settle() {
    await new Promise((resolve) => setTimeout(resolve));
    await TestBed.inject(ApplicationRef).whenStable();
  }

  /** Opens the dialog; the answer resolves when it is closed. */
  async function open(
    sharedWith: ApiSchemas['GroupRef'][],
    groups: ApiSchemas['GroupSummary'][] = GROUPS,
  ): Promise<{ touched: Promise<boolean> }> {
    const api = TestBed.inject(ApiClient);
    const touched = askShare(TestBed.inject(MatDialog), {
      name: 'O-ring demo',
      sharedWith,
      share: (groupId) => api.shareSetup(SETUP_ID, groupId),
      unshare: (groupId) => api.unshareSetup(SETUP_ID, groupId),
    });
    (await sent(http, '/api/v1/groups')).flush(groups);
    await settle();
    return { touched };
  }

  it('REQ-GR-073: one choice per group, left groups only removable', async () => {
    const left = { id: '99999999-0000-4000-8000-000000000004', name: 'Old team' };
    const { touched } = await open([O_RING_TEAM, left]);
    expect(text(overlay().querySelector('h2'))).toBe('Share “O-ring demo”');
    expect(choices(overlay())).toEqual([
      'Materials team',
      '*O-ring team',
      '*Old team (you left this group)',
    ]);

    choose(overlay(), 'Materials team');
    choose(overlay(), 'Old team (you left this group)');
    button(overlay(), 'Save').click();
    const added = await sent(http, sharePath(MATERIALS_TEAM));
    expect(added.request.method).toBe('PUT');
    added.flush(null, NO_CONTENT);
    const removed = await sent(http, sharePath(left));
    expect(removed.request.method).toBe('DELETE');
    removed.flush(null, NO_CONTENT);
    expect(await touched).toBe(true);
  });

  it('REQ-GR-073: no group yet links to creating one', async () => {
    const { touched } = await open([], [GROUPS[2]]);
    expect(text(overlay())).toContain('You are not in any group yet.');
    const link = overlay().querySelector('mat-dialog-content a');
    expect(text(link)).toBe('Create a group');
    expect(link?.getAttribute('href')).toBe('/groups');
    expect(buttonNames(overlay())).toEqual(['Close']);
    button(overlay(), 'Close').click();
    expect(await touched).toBe(false);
  });

  it('REQ-GR-073: Cancel discards, and Save without a difference sends nothing', async () => {
    const first = await open([O_RING_TEAM]);
    choose(overlay(), 'O-ring team');
    button(overlay(), 'Cancel').click();
    expect(await first.touched).toBe(false);

    const second = await open([O_RING_TEAM]);
    button(overlay(), 'Save').click();
    expect(await second.touched).toBe(false);
  });

  it('REQ-GR-032: a refusal is shown, and the next Save sends only what is left', async () => {
    const { touched } = await open([]);
    choose(overlay(), 'Materials team');
    choose(overlay(), 'O-ring team');
    button(overlay(), 'Save').click();
    (await sent(http, sharePath(MATERIALS_TEAM))).flush(null, NO_CONTENT);
    const detail = 'You are not a member of this group.';
    (await sent(http, sharePath(O_RING_TEAM))).flush(...refused(422, detail));
    await settle();
    expect(text(overlay().querySelector('[role="alert"]'))).toBe(detail);

    button(overlay(), 'Save').click();
    (await sent(http, sharePath(O_RING_TEAM))).flush(null, NO_CONTENT);
    expect(await touched).toBe(true);
  });

  it('says when the groups could not be loaded and tries again', async () => {
    const touched = askShare(TestBed.inject(MatDialog), {
      name: 'O-ring demo',
      sharedWith: [],
      share: () => TestBed.inject(ApiClient).shareSetup(SETUP_ID, ''),
      unshare: () => TestBed.inject(ApiClient).unshareSetup(SETUP_ID, ''),
    });
    (await sent(http, '/api/v1/groups')).flush(null, { status: 500, statusText: 'Error' });
    await settle();
    expect(text(overlay())).toContain('The groups could not be loaded.');
    button(overlay(), 'Try again').click();
    (await sent(http, '/api/v1/groups')).flush(GROUPS);
    await settle();
    expect(choices(overlay()).length).toBe(2);
    button(overlay(), 'Cancel').click();
    await touched;
  });
});
