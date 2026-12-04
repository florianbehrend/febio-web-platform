import { DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { Router, RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatDialog } from '@angular/material/dialog';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { firstValueFrom } from 'rxjs';
import { ApiClient } from '../../../core/api/api-client';
import type { ApiSchemas } from '../../../core/api/api-client';
import { toFormErrors } from '../../../core/api/problem';
import { ConfirmDialog, ConfirmDialogData } from '../dialogs/confirm-dialog';
import { NameDialog, NameDialogData } from '../dialogs/name-dialog';

type SetupSummary = ApiSchemas['SetupSummary'];

const COPY_SUFFIX = ' copy';
const MAX_NAME_LENGTH = 100;

/** The name the API gives a copy by default; offered so that it can be changed (REQ-SI-006). */
export function copyName(name: string): string {
  return name.slice(0, MAX_NAME_LENGTH - COPY_SUFFIX.length).trimEnd() + COPY_SUFFIX;
}

/** The list of simulation setups (REQ-SI-001, REQ-SI-002, REQ-SI-006). */
@Component({
  selector: 'app-setup-list',
  imports: [DatePipe, RouterLink, MatButtonModule, MatIconModule, MatProgressBarModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './setup-list.html',
  styleUrl: './setup-list.scss',
})
export class SetupList {
  private readonly api = inject(ApiClient);
  private readonly dialog = inject(MatDialog);
  private readonly router = inject(Router);

  protected readonly setups = signal<SetupSummary[] | null>(null);
  protected readonly failed = signal(false);
  protected readonly message = signal('');

  constructor() {
    this.load();
  }

  protected load(): void {
    this.failed.set(false);
    this.api.listSetups().subscribe({
      next: (setups) => this.setups.set(setups),
      error: () => this.failed.set(true),
    });
  }

  protected create(): void {
    this.dialog.open<NameDialog, NameDialogData>(NameDialog, {
      data: {
        title: 'New setup',
        action: 'Create',
        initialName: '',
        save: async (name) => {
          try {
            const setup = await firstValueFrom(this.api.createSetup(name));
            await this.router.navigate(['/setups', setup.setup_id]);
            return null;
          } catch (error) {
            return toFormErrors(error);
          }
        },
      },
    });
  }

  protected rename(setup: SetupSummary): void {
    this.dialog.open<NameDialog, NameDialogData>(NameDialog, {
      data: {
        title: 'Rename setup',
        action: 'Rename',
        initialName: setup.name,
        save: async (name) => {
          try {
            await firstValueFrom(this.api.renameSetup(setup.setup_id, name));
            this.load();
            return null;
          } catch (error) {
            return toFormErrors(error);
          }
        },
      },
    });
  }

  /** Copy the setup with everything entered for it and open the copy (REQ-SI-006). */
  protected duplicate(setup: SetupSummary): void {
    this.dialog.open<NameDialog, NameDialogData>(NameDialog, {
      data: {
        title: 'Duplicate setup',
        action: 'Duplicate',
        initialName: copyName(setup.name),
        save: async (name) => {
          try {
            const copy = await firstValueFrom(this.api.duplicateSetup(setup.setup_id, name));
            await this.router.navigate(['/setups', copy.setup_id]);
            return null;
          } catch (error) {
            return toFormErrors(error);
          }
        },
      },
    });
  }

  protected async remove(setup: SetupSummary): Promise<void> {
    const confirmed = await firstValueFrom(
      this.dialog
        .open<ConfirmDialog, ConfirmDialogData, boolean>(ConfirmDialog, {
          data: {
            title: 'Delete setup?',
            message: `"${setup.name}" is deleted with its geometry and everything entered for it. This cannot be undone.`,
            action: 'Delete',
          },
        })
        .afterClosed(),
    );
    if (!confirmed) {
      return;
    }
    this.message.set('');
    try {
      await firstValueFrom(this.api.deleteSetup(setup.setup_id));
    } catch (error) {
      this.message.set(toFormErrors(error).formError ?? '');
    }
    this.load();
  }
}
