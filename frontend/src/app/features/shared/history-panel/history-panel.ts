import { formatDate } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  Injector,
  LOCALE_ID,
  afterNextRender,
  computed,
  inject,
  signal,
  viewChildren,
} from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MAT_DIALOG_DATA, MatDialog, MatDialogModule } from '@angular/material/dialog';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { Observable, firstValueFrom } from 'rxjs';
import type { ApiSchemas } from '../../../core/api/api-client';
import { HistoryEntry, entryLines, entryMark } from '../history-labels';
import { relativeTime } from './relative-time';

export interface HistoryPanelData {
  /** "History of <item name>", or what the entries have in common. */
  heading: string;
  /** Only the entries after a version are listed, so the last one is not the oldest. */
  partial?: boolean;
  /** Reads the page after a cursor; null for the newest entries. */
  load: (cursor: string | null) => Observable<ApiSchemas['HistoryPage']>;
}

/** The kinds an item starts with: with only one of them nothing has changed (REQ-CH-073). */
const FIRST_KINDS: readonly HistoryEntry['kind'][] = [
  'created',
  'duplicated',
  'copied',
  'baseline',
];

/** Opens the history as a side sheet; Esc closes it and gives the focus back (REQ-CH-076). */
export function openHistory(dialog: MatDialog, data: HistoryPanelData): void {
  dialog.open<HistoryPanel, HistoryPanelData>(HistoryPanel, {
    data,
    autoFocus: 'dialog',
    position: { top: '0', right: '0' },
    width: 'min(480px, 100vw)',
    maxWidth: '100vw',
    height: '100dvh',
    maxHeight: '100dvh',
  });
}

/**
 * Who changed what in a setup or material, newest first (spec 014, contracts/ui-screens.md;
 * REQ-CH-071 to REQ-CH-077).
 */
@Component({
  selector: 'app-history-panel',
  imports: [MatButtonModule, MatDialogModule, MatProgressBarModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './history-panel.html',
  styleUrl: './history-panel.scss',
})
export class HistoryPanel {
  protected readonly data = inject<HistoryPanelData>(MAT_DIALOG_DATA);
  private readonly locale = inject(LOCALE_ID);
  private readonly injector = inject(Injector);
  private readonly items = viewChildren<ElementRef<HTMLElement>>('item');

  private readonly entries = signal<HistoryEntry[]>([]);
  private readonly cursor = signal<string | null>(null);
  protected readonly state = signal<'loading' | 'loaded' | 'error'>('loading');
  protected readonly rows = computed(() =>
    this.entries().map((entry) => ({
      entry,
      by: author(entry),
      mark: entryMark(entry.source),
      ago: relativeTime(entry.changed_at, this.locale),
      time: formatDate(entry.changed_at, 'd MMM y, HH:mm', this.locale),
      lines: entryLines(entry),
    })),
  );
  protected readonly hasOlder = computed(() => this.cursor() !== null);
  /** What the end of the list means, once it is reached (REQ-CH-072, REQ-CH-073). */
  protected readonly end = computed(() => {
    const entries = this.entries();
    if (this.state() !== 'loaded' || this.hasOlder() || this.data.partial) {
      return '';
    }
    return entries.length === 1 && FIRST_KINDS.includes(entries[0].kind)
      ? 'No changes yet.'
      : 'This is the oldest entry.';
  });

  constructor() {
    void this.load();
  }

  /** Read the next page, or the first one. */
  protected async load(): Promise<void> {
    this.state.set('loading');
    const shown = this.entries().length;
    try {
      const page = await firstValueFrom(this.data.load(this.cursor()));
      this.entries.update((entries) => [...entries, ...page.entries]);
      this.cursor.set(page.next_cursor);
      this.state.set('loaded');
      if (shown > 0) {
        // "Show older changes" had the focus: go on reading at the first entry it added.
        afterNextRender(() => this.items()[shown]?.nativeElement.focus(), {
          injector: this.injector,
        });
      }
    } catch {
      this.state.set('error');
    }
  }
}

/**
 * The display name, or null for an entry without an account: a server command, whose mark says
 * so, or the start of a history (REQ-CH-020, REQ-CH-030).
 */
function author(entry: HistoryEntry): string | null {
  if (entry.changed_by === null) {
    return entry.source === 'administrator' || entry.source === 'system' ? null : 'unknown';
  }
  return entry.changed_by_deactivated ? `${entry.changed_by} (deactivated)` : entry.changed_by;
}
