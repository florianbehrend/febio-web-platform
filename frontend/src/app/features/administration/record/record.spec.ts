import { ComponentFixture, TestBed } from '@angular/core/testing';
import { formatDate } from '@angular/common';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import type { ApiSchemas } from '../../../core/api/api-client';
import { NOT_ALLOWED_PROBLEM, entry } from '../testing/administration-fixtures';
import { AdministrationRecord } from './record';
import { actionInWords, outcomeInWords, targetInWords } from './record-words';

const URL = '/api/v1/admin/record';

/** A time as the screen shows it, with every kind of space as one plain space. */
function when(value: string): string {
  return formatDate(value, 'medium', 'en-US').replace(/\s+/g, ' ');
}

describe('Record (Administration)', () => {
  let fixture: ComponentFixture<AdministrationRecord>;
  let http: HttpTestingController;
  let el: HTMLElement;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  async function open(page: ApiSchemas['RecordPage']) {
    fixture = TestBed.createComponent(AdministrationRecord);
    el = fixture.nativeElement as HTMLElement;
    http.expectOne(URL).flush(page);
    await settle();
  }

  async function settle() {
    await fixture.whenStable();
    fixture.detectChanges();
  }

  function text(node: Element | null | undefined): string {
    return (node?.textContent ?? '').replace(/\s+/g, ' ').trim();
  }

  function rows(): string[][] {
    return [...el.querySelectorAll('tbody tr')].map((tr) => [...tr.children].map(text));
  }

  function older(): HTMLButtonElement | undefined {
    return [...el.querySelectorAll('button')].find(
      (button) => text(button) === 'Show older entries',
    );
  }

  it('REQ-AD-062: the record lists entries newest first with actor, action, target and outcome', async () => {
    const newest = entry(5, { action: 'account_deactivated', details: { sessions_ended: 2 } });
    const refused = entry(4, {
      action: 'administrator_revoked',
      target_name: 'Carla Example',
      outcome: 'refused',
      reason: 'last_administrator',
    });
    const noTarget = entry(3, { target_name: null, outcome: 'refused', reason: 'not_found' });
    await open({ entries: [newest, refused, noTarget], next_cursor: 'b2xkZXI' });

    expect(text(el.querySelector('table caption'))).toBe('Administrator actions, newest first');
    const head = [...el.querySelectorAll('thead th')];
    expect(head.map(text)).toEqual(['Time', 'Who', 'Action', 'Applied to', 'Outcome']);
    expect(head.every((th) => th.getAttribute('scope') === 'col')).toBe(true);
    // In the order of the answer, which is newest first.
    expect(rows()).toEqual([
      [when(newest.created_at), 'Carla Example', 'Deactivated an account', 'Dan Example', 'Done'],
      [
        when(refused.created_at),
        'Carla Example',
        'Took the administrator role back',
        'Carla Example',
        'Refused: the platform needs at least one active administrator',
      ],
      [when(noTarget.created_at), 'Carla Example', 'Created an account', '–', 'Refused: not found'],
    ]);

    // "Show older entries" adds the next page below.
    older()!.click();
    const next = http.expectOne(`${URL}?cursor=b2xkZXI`);
    next.flush({ entries: [entry(2), entry(1)], next_cursor: null });
    await settle();
    expect(rows().length).toBe(5);
    expect(rows()[4][0]).toBe(when(entry(1).created_at));
    expect(older()).toBeUndefined();
  });

  it('REQ-AD-065: an entry of a command shows "Server command"', async () => {
    await open({
      entries: [
        entry(2, {
          actor_kind: 'server_command',
          actor_name: null,
          action: 'password_set_by_command',
        }),
        entry(1, { actor_kind: 'server_command', actor_name: null }),
      ],
      next_cursor: null,
    });
    expect(rows().map((row) => row.slice(1, 3))).toEqual([
      ['Server command', 'Set a password'],
      ['Server command', 'Created an account'],
    ]);
    expect(older()).toBeUndefined();
  });

  it('REQ-AD-062, REQ-AD-030: a transfer says what went to whom', async () => {
    const details = { from_name: 'Emre Example', to_name: 'Bert Example', setups: 4, materials: 2 };
    const transferred = (change: Partial<ApiSchemas['RecordEntryView']>) =>
      entry(1, { action: 'ownership_transferred', ...change });
    await open({
      entries: [
        transferred({
          entry_id: 4,
          target_kind: 'items',
          target_name: 'Emre Example',
          details: { ...details, source: 'account' },
        }),
        transferred({
          entry_id: 3,
          target_kind: 'items',
          target_name: null,
          details: { ...details, source: 'no_owner', from_name: null },
        }),
        transferred({
          entry_id: 2,
          target_kind: 'setup',
          target_name: 'O-ring seal',
          details: { ...details, source: 'item', setups: 1, materials: 0 },
        }),
      ],
      next_cursor: null,
    });
    expect(rows().map((row) => row.slice(2, 4))).toEqual([
      ['Transferred ownership', 'Items of Emre Example → Bert Example'],
      ['Transferred ownership', 'Items without an owner → Bert Example'],
      ['Transferred ownership', 'O-ring seal → Bert Example'],
    ]);

    // A refused transfer may name no new owner; nothing raw is shown.
    expect(
      targetInWords(
        transferred({ target_kind: 'material', target_name: 'Steel', details: { source: 'item' } }),
      ),
    ).toBe('Steel');
    expect(
      targetInWords(transferred({ target_kind: 'items', target_name: null, details: {} })),
    ).toBe('Items without an owner');
    expect(
      targetInWords(
        transferred({ target_kind: 'items', target_name: null, details: { source: 'account' } }),
      ),
    ).toBe('Items of an account');
    expect(
      targetInWords(transferred({ target_kind: 'setup', target_name: null, details: {} })),
    ).toBe('A setup');
    // Other actions keep the name they apply to.
    expect(targetInWords(entry(1))).toBe('Dan Example');
    expect(targetInWords(entry(1, { target_name: null }))).toBe('–');
  });

  it('REQ-AD-062: an empty record says so', async () => {
    await open({ entries: [], next_cursor: null });
    expect(el.querySelector('table')).toBeNull();
    expect(text(el.querySelector('.empty'))).toBe('No administrator actions yet.');
  });

  it('REQ-AD-062: no entry shows a raw code of this feature', () => {
    for (const action of [
      'account_created',
      'temporary_password_set',
      'password_set_by_command',
      'account_deactivated',
      'account_reactivated',
      'administrator_granted',
      'administrator_revoked',
      'ownership_transferred',
      'group_manager_named',
      'group_deleted',
      'item_shared',
      'item_unshared',
    ]) {
      expect(actionInWords(action)).not.toContain('_');
    }
    for (const reason of [
      'last_administrator',
      'own_account',
      'not_found',
      'target_deactivated',
      'duplicate_sign_in_name',
      'password_rule',
      'predefined_material',
      'has_active_manager',
      'not_a_member',
      'owner_active',
      'own_group',
      'not_shareable',
    ]) {
      expect(outcomeInWords('refused', reason)).toMatch(/^Refused: [^_]+$/);
    }
    // A code this version does not know is shown as it is, rather than hidden.
    expect(actionInWords('something_new')).toBe('something_new');
    expect(outcomeInWords('refused', 'something_new')).toBe('Refused: something_new');
    expect(outcomeInWords('refused', null)).toBe('Refused');
    expect(outcomeInWords('done', null)).toBe('Done');
  });

  it('REQ-AD-062: a record that cannot be loaded offers to try again', async () => {
    fixture = TestBed.createComponent(AdministrationRecord);
    el = fixture.nativeElement as HTMLElement;
    http.expectOne(URL).flush(null, { status: 503, statusText: 'Unavailable' });
    await settle();
    expect(text(el.querySelector('[role="alert"]'))).toContain('The record could not be loaded.');

    [...el.querySelectorAll('button')].find((button) => text(button) === 'Try again')!.click();
    http.expectOne(URL).flush({ entries: [entry(1)], next_cursor: 'YQ' });
    await settle();
    expect(rows().length).toBe(1);

    // Older entries that cannot be loaded keep the ones already shown.
    older()!.click();
    http.expectOne(`${URL}?cursor=YQ`).flush(null, { status: 503, statusText: 'Unavailable' });
    await settle();
    expect(rows().length).toBe(1);
    expect(text(el.querySelector('[role="alert"]'))).toContain(
      'The older entries could not be loaded.',
    );
    expect(older()).toBeTruthy();
  });

  it('REQ-AD-088: a 403 shows no second message here', async () => {
    fixture = TestBed.createComponent(AdministrationRecord);
    el = fixture.nativeElement as HTMLElement;
    http.expectOne(URL).flush(NOT_ALLOWED_PROBLEM, { status: 403, statusText: 'Forbidden' });
    await settle();
    expect(text(el.querySelector('[role="alert"]'))).toBe('');
  });
});
