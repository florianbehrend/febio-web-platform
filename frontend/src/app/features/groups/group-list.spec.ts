import { Component } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { MATERIAL_ANIMATIONS } from '@angular/material/core';
import { Router, provideRouter } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import type { ApiSchemas } from '../../core/api/api-client';
import { MATERIALS_TEAM, O_RING_TEAM } from '../setups/testing/setup-fixtures';
import { GroupList } from './group-list';
import { asManager, groupSummary } from './testing/group-fixtures';
import { button, overlay, refused, sent, text, type } from './testing/screen';

@Component({ template: '' })
class Blank {}

const URL = '/api/v1/groups';

describe('GroupList page', () => {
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
          { path: 'groups', component: GroupList },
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

  async function open(groups: ApiSchemas['GroupSummary'][]) {
    const opened = harness.navigateByUrl('/groups', GroupList);
    (await sent(http, URL)).flush(groups);
    await opened;
    await settle();
    el = harness.routeNativeElement as HTMLElement;
  }

  function sections(): string[][] {
    return [...el.querySelectorAll('section section')].map((section) => [
      text(section.querySelector('h2')),
      ...[...section.querySelectorAll('li')].map((row) => [...row.children].map(text).join(' ')),
    ]);
  }

  it('REQ-GR-077: my groups come first, then the others, with member counts', async () => {
    await open([
      groupSummary(O_RING_TEAM.id, O_RING_TEAM.name, 3, { i_am_member: true }),
      groupSummary(MATERIALS_TEAM.id, MATERIALS_TEAM.name, 1),
    ]);
    expect(sections()).toEqual([
      ['My groups', 'O-ring team 3 members'],
      ['Other groups', 'Materials team 1 member'],
    ]);
    expect(el.querySelector('li a')?.getAttribute('href')).toBe(`/groups/${O_RING_TEAM.id}`);
  });

  it('REQ-GR-077: says when there is no group yet', async () => {
    await open([]);
    expect(text(el)).toContain('You are not in any group yet.');
    expect(text(el)).toContain('There are no other groups.');
  });

  it('REQ-GR-077, REQ-GR-003: creates a group; a name in use is said at the field', async () => {
    await open([]);
    button(el, 'Create group').click();
    await settle();
    type(overlay(), ' O-ring team ');
    button(overlay(), 'Create').click();
    const taken = 'A group named “O-ring team” already exists.';
    const first = await sent(http, URL);
    expect(first.request.body).toEqual({ name: 'O-ring team' });
    first.flush(...refused(409, taken));
    await settle();
    expect(text(overlay().querySelector('mat-error'))).toBe(taken);

    type(overlay(), 'O-ring team 2');
    button(overlay(), 'Create').click();
    (await sent(http, URL)).flush(asManager());
    await settle();
    expect(TestBed.inject(Router).url).toBe(`/groups/${O_RING_TEAM.id}`);
  });

  it('REQ-GR-002: the name has at most 80 characters', async () => {
    await open([]);
    button(el, 'Create group').click();
    await settle();
    expect(overlay().querySelector('input')?.maxLength).toBe(80);
  });

  it('says when the groups could not be loaded and tries again', async () => {
    const opened = harness.navigateByUrl('/groups', GroupList);
    (await sent(http, URL)).flush(null, { status: 500, statusText: 'Error' });
    await opened;
    await settle();
    el = harness.routeNativeElement as HTMLElement;
    expect(text(el.querySelector('[role="alert"]'))).toContain('The groups could not be loaded.');
    button(el, 'Try again').click();
    (await sent(http, URL)).flush([]);
    await settle();
    expect(text(el)).toContain('My groups');
  });
});
