import { TestBed } from '@angular/core/testing';
import { MAT_DIALOG_DATA } from '@angular/material/dialog';
import { Observable, of, throwError } from 'rxjs';
import type { ApiSchemas } from '../../../core/api/api-client';
import type { HistoryEntry } from '../history-labels';
import { HistoryPanel, HistoryPanelData } from './history-panel';

type Page = ApiSchemas['HistoryPage'];

const NOW = new Date(2026, 11, 3, 15, 0);

function entry(over: Partial<HistoryEntry> = {}): HistoryEntry {
  return {
    version: 9,
    kind: 'changed',
    source: 'request',
    changed_by: 'Bert Example',
    changed_by_deactivated: false,
    changed_by_me: false,
    changed_at: new Date(2026, 11, 3, 13, 0).toISOString(),
    changes: [
      {
        field: 'part.mesh_size',
        subject: { part: 'Housing' },
        old: 0.4,
        new: 0.25,
        unit: 'mm',
      },
    ],
    ...over,
  };
}

const CREATED = entry({ version: 1, kind: 'created', changes: [] });

describe('HistoryPanel', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(NOW);
  });
  afterEach(() => vi.useRealTimers());

  /** Opens the panel; each call of `load` gets the next answer. */
  async function open(answers: Observable<Page>[], over: Partial<HistoryPanelData> = {}) {
    const load = vi.fn((cursor: string | null) => {
      void cursor;
      return answers.shift()!;
    });
    TestBed.configureTestingModule({
      providers: [
        { provide: MAT_DIALOG_DATA, useValue: { heading: 'History of Seal A', load, ...over } },
      ],
    });
    const fixture = TestBed.createComponent(HistoryPanel);
    document.body.append(fixture.nativeElement);
    await settle();
    async function settle() {
      await new Promise((resolve) => setTimeout(resolve));
      fixture.detectChanges();
      await fixture.whenStable();
    }
    const el = fixture.nativeElement as HTMLElement;
    const text = () => el.textContent!.replace(/\s+/g, ' ');
    const items = () => [...el.querySelectorAll('li')];
    const button = (label: string) =>
      [...el.querySelectorAll('button')].find((b) => b.textContent?.trim() === label);
    return { el, load, settle, text, items, button };
  }

  const page = (entries: HistoryEntry[], next: string | null = null) =>
    of<Page>({ entries, next_cursor: next });

  it('REQ-CH-071: an entry shows time, name, version and "old → new" with units', async () => {
    const { items } = await open([
      page([
        entry(),
        entry({ version: 8, source: 'processing', changed_by_deactivated: true }),
        entry({ version: 7, source: 'administrator', changed_by: null }),
        CREATED,
      ]),
    ]);
    const words = items().map((item) => item.textContent!.replace(/\s+/g, ' '));
    expect(words[0]).toContain('2 hours ago');
    expect(words[0]).toContain('Bert Example');
    expect(words[0]).toContain('version 9');
    expect(words[0]).toContain('Maximum mesh size of Housing: 0.4 mm → 0.25 mm');
    expect(words[0]).not.toContain('by ');
    expect(words[1]).toContain('Bert Example (deactivated) by processing');
    expect(words[2]).toContain('by an administrator');
    expect(items()[2].querySelector('.name')).toBeNull();
    expect(words[3]).toContain('Created');
  });

  it('REQ-CH-075: times are shown in local time with the full date and time available', async () => {
    const at = (date: Date) => entry({ changed_at: date.toISOString() });
    const { items } = await open([
      page([
        at(new Date(2026, 11, 3, 15, 1)),
        at(new Date(2026, 11, 3, 14, 59)),
        at(new Date(2026, 11, 1, 14, 2)),
        at(new Date(2025, 9, 1, 14, 2)),
      ]),
    ]);
    const times = items().map((item) => item.querySelector('time')!);
    expect(times.map((time) => time.firstChild!.textContent!.trim())).toEqual([
      'just now',
      '1 minute ago',
      '2 days ago',
      '1 year ago',
    ]);
    expect(times[2].title).toBe('1 Dec 2026, 14:02');
    expect(times[2].querySelector('.visually-hidden')?.textContent).toContain('1 Dec 2026, 14:02');
  });

  it('REQ-CH-010: a vector is shown as direction and size, or as three components', async () => {
    const { text } = await open([
      page([
        entry({
          changes: [
            {
              field: 'part.movement',
              subject: { part: 'Housing' },
              old: { x: 0, y: -4, z: 0 },
              new: { x: 1, y: -4, z: 0 },
              unit: 'mm',
            },
          ],
        }),
      ]),
    ]);
    expect(text()).toContain('Movement of Housing: 4 mm in −y → (1, −4, 0) mm');
  });

  it('REQ-CH-072: older entries load on request and the oldest entry is announced', async () => {
    const { load, items, button, settle, text, el } = await open([
      page([entry()], '41'),
      page([entry({ version: 2 }), CREATED]),
    ]);
    expect(load).toHaveBeenCalledExactlyOnceWith(null);
    expect(text()).not.toContain('oldest entry');
    button('Show older changes')!.click();
    await settle();
    expect(load).toHaveBeenLastCalledWith('41');
    expect(items().length).toBe(3);
    expect(document.activeElement).toBe(items()[1]);
    expect(button('Show older changes')).toBeUndefined();
    expect(el.querySelector('[role="status"]')?.textContent).toBe('This is the oldest entry.');
  });

  for (const kind of ['created', 'duplicated', 'copied', 'baseline'] as const) {
    it(`REQ-CH-073: only a first entry (${kind}) says that there are no changes yet`, async () => {
      const { text } = await open([page([{ ...CREATED, kind }])]);
      expect(text()).toContain('No changes yet.');
      expect(text()).not.toContain('oldest entry');
    });
  }

  it('REQ-CH-074: a list since a version names no oldest entry', async () => {
    const { text } = await open([page([entry()])], { partial: true });
    expect(text()).not.toContain('oldest entry');
    expect(text()).not.toContain('No changes yet');
  });

  it('REQ-CH-076: old and new value are told apart in words, not by colour', async () => {
    const { el } = await open([page([entry()])]);
    const spoken = el.querySelector('.change .visually-hidden');
    expect(spoken?.textContent).toBe('Maximum mesh size of Housing, was 0.4 mm, now 0.25 mm');
    expect(el.querySelector('.change [aria-hidden="true"]')?.textContent).toContain('→');
  });

  it('REQ-CH-077: a failed load offers "Try again"', async () => {
    const { el, button, settle, items } = await open([
      throwError(() => new Error('offline')),
      page([entry()]),
    ]);
    expect(el.querySelector('[role="alert"]')?.textContent).toBe(
      'The history could not be loaded.',
    );
    button('Try again')!.click();
    await settle();
    expect(items().length).toBe(1);
    expect(el.querySelector('[role="alert"]')).toBeNull();
  });
});
