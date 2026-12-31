import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatCheckboxModule } from '@angular/material/checkbox';
import {
  MAT_DIALOG_DATA,
  MatDialog,
  MatDialogModule,
  MatDialogRef,
} from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { Observable, firstValueFrom } from 'rxjs';
import { toFormErrors } from '../../../core/api/problem';

export interface PickItem {
  id: string;
  name: string;
}

export interface PickDialogData {
  title: string;
  /** Label of the search field, e.g. "Search by name". */
  search: string;
  /** Label of the confirming button, e.g. "Add". */
  action: string;
  /** Read when the dialog opens: what can be chosen, and what to say when that is nothing. */
  load: () => Observable<{ items: PickItem[]; none: string }>;
  /** Applies the action to one chosen item. */
  apply: (id: string) => Observable<unknown>;
}

/**
 * Opens the dialog. Resolves once it is closed: whether something was sent, so that what the
 * opener shows may be out of date.
 */
export async function askPick(dialog: MatDialog, data: PickDialogData): Promise<boolean> {
  let touched = false;
  const apply = (id: string) => {
    touched = true;
    return data.apply(id);
  };
  const ref = dialog.open<PickDialog, PickDialogData>(PickDialog, { data: { ...data, apply } });
  await firstValueFrom(ref.afterClosed());
  return touched;
}

/**
 * Choose several items from a list that can be searched by name, and apply one action to each:
 * new members of a group (REQ-GR-081), own items to share with it (REQ-GR-080).
 */
@Component({
  selector: 'app-pick-dialog',
  imports: [
    MatButtonModule,
    MatCheckboxModule,
    MatDialogModule,
    MatFormFieldModule,
    MatInputModule,
    MatProgressBarModule,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <h2 mat-dialog-title>{{ data.title }}</h2>
    <mat-dialog-content class="content">
      @if (items(); as items) {
        @if (items.length) {
          <mat-form-field appearance="outline" subscriptSizing="dynamic">
            <mat-label>{{ data.search }}</mat-label>
            <input matInput type="search" cdkFocusInitial (input)="search($event)" />
          </mat-form-field>
          <div class="choices" role="group" [attr.aria-label]="data.title">
            @for (item of shown(); track item.id) {
              <mat-checkbox [checked]="chosen().has(item.id)" (change)="toggle(item.id)">{{
                item.name
              }}</mat-checkbox>
            }
          </div>
          <p class="note" role="status">
            {{ shown().length ? chosen().size + ' selected' : 'No name matches the search.' }}
          </p>
        } @else {
          <p class="note">{{ none() }}</p>
        }
      } @else if (!failed()) {
        <mat-progress-bar mode="indeterminate" aria-label="Loading" />
      }
      <p class="message" role="alert">
        @if (failed()) {
          The list could not be loaded.
          <button mat-button type="button" (click)="load()">Try again</button>
        } @else {
          {{ message() }}
        }
      </p>
    </mat-dialog-content>
    <mat-dialog-actions align="end">
      @if (items()?.length === 0) {
        <button mat-button type="button" mat-dialog-close>Close</button>
      } @else {
        <button mat-button type="button" mat-dialog-close>Cancel</button>
        <button mat-flat-button type="button" (click)="apply()">{{ data.action }}</button>
      }
    </mat-dialog-actions>
  `,
  styles: `
    .content {
      display: flex;
      flex-direction: column;
      gap: var(--app-space-3);
      min-width: min(400px, 72vw);
    }

    /* Room for the label on the border, which the content would cut off. */
    mat-form-field {
      margin-top: var(--app-space-2);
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
      min-height: 1lh;
      margin: 0;
    }

    .note {
      color: var(--mat-sys-on-surface-variant);
    }

    .message {
      color: var(--mat-sys-error);
    }
  `,
})
export class PickDialog {
  protected readonly data = inject<PickDialogData>(MAT_DIALOG_DATA);
  private readonly ref = inject<MatDialogRef<PickDialog>>(MatDialogRef);

  protected readonly items = signal<PickItem[] | null>(null);
  protected readonly none = signal('');
  protected readonly failed = signal(false);
  protected readonly message = signal('');
  /** The chosen items, also those the search hides. */
  protected readonly chosen = signal<ReadonlySet<string>>(new Set());
  private readonly query = signal('');
  protected readonly shown = computed(() => {
    const query = this.query().trim().toLocaleLowerCase();
    return (this.items() ?? []).filter((item) => item.name.toLocaleLowerCase().includes(query));
  });
  private busy = false;

  constructor() {
    this.load();
  }

  protected load(): void {
    this.failed.set(false);
    this.data.load().subscribe({
      next: ({ items, none }) => {
        this.none.set(none);
        this.items.set(items);
      },
      error: () => this.failed.set(true),
    });
  }

  protected search(event: Event): void {
    this.query.set((event.target as HTMLInputElement).value);
  }

  protected toggle(id: string): void {
    this.message.set('');
    this.chosen.update((chosen) => {
      const next = new Set(chosen);
      if (!next.delete(id)) {
        next.add(id);
      }
      return next;
    });
  }

  /** One after the other; the first refusal is shown and what is not done stays chosen. */
  protected async apply(): Promise<void> {
    if (this.busy || !this.items()) {
      return;
    }
    if (this.chosen().size === 0) {
      this.message.set('Choose at least one.');
      return;
    }
    this.busy = true;
    this.message.set('');
    try {
      // In the order of the list.
      for (const { id } of this.items() ?? []) {
        if (this.chosen().has(id)) {
          await firstValueFrom(this.data.apply(id));
          this.items.update((items) => items && items.filter((item) => item.id !== id));
          this.chosen.update((chosen) => new Set([...chosen].filter((other) => other !== id)));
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
