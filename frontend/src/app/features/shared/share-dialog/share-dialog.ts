import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatCheckboxModule } from '@angular/material/checkbox';
import {
  MAT_DIALOG_DATA,
  MatDialog,
  MatDialogModule,
  MatDialogRef,
} from '@angular/material/dialog';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { Observable, firstValueFrom } from 'rxjs';
import { ApiClient } from '../../../core/api/api-client';
import type { ApiSchemas } from '../../../core/api/api-client';
import { toFormErrors } from '../../../core/api/problem';

type GroupRef = ApiSchemas['GroupRef'];

export interface ShareDialogData {
  /** Name of the item, for the title. */
  name: string;
  /** The groups the item is shared with now. */
  sharedWith: readonly GroupRef[];
  share: (groupId: string) => Observable<unknown>;
  unshare: (groupId: string) => Observable<unknown>;
}

/**
 * Opens the dialog. Resolves once it is closed: whether something was sent, so that what the
 * opener shows may be out of date.
 */
export async function askShare(dialog: MatDialog, data: ShareDialogData): Promise<boolean> {
  let touched = false;
  const noted = (send: (groupId: string) => Observable<unknown>) => (groupId: string) => {
    touched = true;
    return send(groupId);
  };
  const ref = dialog.open<ShareDialog, ShareDialogData>(ShareDialog, {
    data: { ...data, share: noted(data.share), unshare: noted(data.unshare) },
  });
  await firstValueFrom(ref.afterClosed());
  return touched;
}

/**
 * With which groups an item is shared (REQ-GR-073): one choice per group the user is in, and
 * the groups the item is shared with that the user has left, which can only be removed. Save
 * sends the differences; the server decides, and its refusal is shown here.
 */
@Component({
  selector: 'app-share-dialog',
  imports: [RouterLink, MatButtonModule, MatCheckboxModule, MatDialogModule, MatProgressBarModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <h2 mat-dialog-title>Share “{{ data.name }}”</h2>
    <mat-dialog-content class="content">
      @if (choices(); as choices) {
        @if (choices.length) {
          <p class="note">Members of the chosen groups may change it. Only you may delete it.</p>
          <div class="choices" role="group" aria-label="Groups">
            @for (choice of choices; track choice.id) {
              <mat-checkbox [checked]="chosen().has(choice.id)" (change)="toggle(choice.id)"
                >{{ choice.name }}{{ choice.left ? ' (you left this group)' : '' }}</mat-checkbox
              >
            }
          </div>
        }
        @if (noGroup()) {
          <p class="note">
            You are not in any group yet.
            <a routerLink="/groups" mat-dialog-close>Create a group</a>
          </p>
        }
      } @else if (!failed()) {
        <mat-progress-bar mode="indeterminate" aria-label="Loading the groups" />
      }
      <p class="message" role="alert">
        @if (failed()) {
          The groups could not be loaded.
          <button mat-button type="button" (click)="load()">Try again</button>
        } @else {
          {{ message() }}
        }
      </p>
    </mat-dialog-content>
    <mat-dialog-actions align="end">
      @if (choices()?.length === 0) {
        <button mat-button type="button" mat-dialog-close>Close</button>
      } @else {
        <button mat-button type="button" mat-dialog-close>Cancel</button>
        <button mat-flat-button type="button" (click)="save()">Save</button>
      }
    </mat-dialog-actions>
  `,
  styles: `
    .content {
      display: flex;
      flex-direction: column;
      gap: var(--app-space-3);
      min-width: min(360px, 72vw);
    }

    .content > * {
      flex-shrink: 0;
    }

    .choices {
      display: flex;
      flex-direction: column;
    }

    .note,
    .message {
      max-width: 48ch;
      margin: 0;
    }

    .note a {
      color: var(--mat-sys-primary);
    }

    .message {
      min-height: 1lh;
      color: var(--mat-sys-error);
    }
  `,
})
export class ShareDialog {
  protected readonly data = inject<ShareDialogData>(MAT_DIALOG_DATA);
  private readonly ref = inject<MatDialogRef<ShareDialog>>(MatDialogRef);
  private readonly api = inject(ApiClient);

  private readonly own = signal<GroupRef[] | null>(null);
  protected readonly failed = signal(false);
  protected readonly message = signal('');
  /** What the server has; follows each sharing that was saved or taken back. */
  private readonly shared = signal<ReadonlySet<string>>(
    new Set(this.data.sharedWith.map((group) => group.id)),
  );
  protected readonly chosen = signal<ReadonlySet<string>>(this.shared());
  private busy = false;

  protected readonly noGroup = computed(() => this.own()?.length === 0);
  protected readonly choices = computed(() => {
    const own = this.own();
    if (!own) {
      return null;
    }
    const left = this.data.sharedWith.filter((group) => !own.some(({ id }) => id === group.id));
    return [
      ...own.map(({ id, name }) => ({ id, name, left: false })),
      ...left.map(({ id, name }) => ({ id, name, left: true })),
    ];
  });

  constructor() {
    this.load();
  }

  protected load(): void {
    this.failed.set(false);
    this.api.listGroups().subscribe({
      next: (groups) => this.own.set(groups.filter((group) => group.i_am_member)),
      error: () => this.failed.set(true),
    });
  }

  protected toggle(groupId: string): void {
    this.message.set('');
    this.chosen.update((chosen) => changed(chosen, groupId, !chosen.has(groupId)));
  }

  protected async save(): Promise<void> {
    if (this.busy) {
      return;
    }
    this.busy = true;
    this.message.set('');
    try {
      for (const { id } of this.choices() ?? []) {
        const wanted = this.chosen().has(id);
        if (wanted !== this.shared().has(id)) {
          await firstValueFrom(wanted ? this.data.share(id) : this.data.unshare(id));
          this.shared.update((shared) => changed(shared, id, wanted));
        }
      }
      this.ref.close();
    } catch (error) {
      this.message.set(toFormErrors(error).formError ?? '');
    } finally {
      this.busy = false;
    }
  }
}

function changed(set: ReadonlySet<string>, id: string, included: boolean): Set<string> {
  const next = new Set(set);
  if (included) {
    next.add(id);
  } else {
    next.delete(id);
  }
  return next;
}
