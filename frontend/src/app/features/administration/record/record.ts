import { DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { ApiClient } from '../../../core/api/api-client';
import type { ApiSchemas } from '../../../core/api/api-client';
import { isForbidden } from '../../../core/api/problem';
import { actionInWords, actorInWords, outcomeInWords, targetInWords } from './record-words';

type Entry = ApiSchemas['RecordEntryView'];

/**
 * "Record": what administrators and server commands did, newest first (REQ-AD-062,
 * REQ-AD-065). It can only be read (REQ-AD-063).
 */
@Component({
  selector: 'app-administration-record',
  imports: [DatePipe, MatButtonModule, MatProgressBarModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './record.html',
  styleUrl: './record.scss',
})
export class AdministrationRecord {
  private readonly api = inject(ApiClient);

  protected readonly action = actionInWords;
  protected readonly actor = actorInWords;
  protected readonly outcome = outcomeInWords;
  protected readonly target = targetInWords;
  /** The entries read so far, newest first; `null` until the first page is there. */
  protected readonly entries = signal<Entry[] | null>(null);
  /** Where the next, older page starts; `null` on the last page. */
  protected readonly nextCursor = signal<string | null>(null);
  protected readonly busy = signal(false);
  protected readonly failed = signal(false);

  constructor() {
    this.load();
  }

  /** Reads the first page, or the next older one once entries are shown. */
  protected load(): void {
    if (this.busy()) {
      return;
    }
    this.busy.set(true);
    this.failed.set(false);
    this.api.adminListRecord(this.entries() ? this.nextCursor() : null).subscribe({
      next: (page) => {
        this.entries.update((shown) => [...(shown ?? []), ...page.entries]);
        this.nextCursor.set(page.next_cursor);
        this.busy.set(false);
      },
      error: (error: unknown) => {
        // 403: the role was taken back; the app says so and shows the start page (REQ-AD-088).
        this.failed.set(!isForbidden(error));
        this.busy.set(false);
      },
    });
  }
}
