import { DatePipe } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  LOCALE_ID,
  computed,
  inject,
  signal,
} from '@angular/core';
import { Router, RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatDialog } from '@angular/material/dialog';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatSlideToggleModule } from '@angular/material/slide-toggle';
import { firstValueFrom } from 'rxjs';
import { ApiClient } from '../../../core/api/api-client';
import type { ApiSchemas } from '../../../core/api/api-client';
import { isForbidden, toFormErrors } from '../../../core/api/problem';
import { visibleItems } from '../../shared/own-items';
import { OwnerLabel } from '../../shared/owner-label/owner-label';
import { staleVersionText } from '../../shared/stale-version-banner/stale-version-text';
import { ConfirmDialog, ConfirmDialogData } from '../dialogs/confirm-dialog';
import { NameDialog, NameDialogData } from '../dialogs/name-dialog';
import { openSetupChanges } from '../dialogs/setup-changes';

type SetupSummary = ApiSchemas['SetupSummary'];

/**
 * The list of simulation setups (REQ-SI-001, REQ-SI-002, REQ-SI-006) with their owners
 * (REQ-OW-032, REQ-OW-035, REQ-OW-036).
 */
@Component({
  selector: 'app-setup-list',
  imports: [
    DatePipe,
    RouterLink,
    MatButtonModule,
    MatIconModule,
    MatProgressBarModule,
    MatSlideToggleModule,
    OwnerLabel,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './setup-list.html',
  styleUrl: './setup-list.scss',
})
export class SetupList {
  private readonly api = inject(ApiClient);
  private readonly dialog = inject(MatDialog);
  private readonly router = inject(Router);
  private readonly locale = inject(LOCALE_ID);

  protected readonly setups = signal<SetupSummary[] | null>(null);
  protected readonly failed = signal(false);
  protected readonly message = signal('');
  /** "Show everyone's": off shows the user's own setups and those without an owner. */
  protected readonly showEveryone = signal(false);
  protected readonly visible = computed(() => {
    const setups = this.setups();
    return setups && visibleItems(setups, this.showEveryone());
  });
  /** No setup of the user's own is listed (REQ-OW-036). */
  protected readonly noOwnItems = computed(
    () => !this.showEveryone() && !(this.setups() ?? []).some((setup) => setup.may_change),
  );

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
            await firstValueFrom(this.api.renameSetup(setup.setup_id, setup.version, name));
            this.load();
            return null;
          } catch (error) {
            if (isForbidden(error)) {
              // The setup has another owner now: show it as it is (REQ-OW-034).
              this.load();
            }
            return toFormErrors(error);
          }
        },
        reload: () => this.load(),
        showChanges: () => openSetupChanges(this.dialog, this.api, setup.setup_id, setup.version),
      },
    });
  }

  /**
   * Copy the setup with everything entered for it and open the copy (REQ-SI-006). As for a
   * copied material, the API names the copy; it is renamed in the workspace.
   */
  protected async duplicate(setup: SetupSummary): Promise<void> {
    this.message.set('');
    try {
      const copy = await firstValueFrom(this.api.duplicateSetup(setup.setup_id));
      await this.router.navigate(['/setups', copy.setup_id]);
    } catch (error) {
      this.message.set(toFormErrors(error).formError ?? '');
    }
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
      await firstValueFrom(this.api.deleteSetup(setup.setup_id, setup.version));
    } catch (error) {
      const { stale, formError } = toFormErrors(error);
      // Nothing was typed, so the list is read again at once (REQ-GR-075).
      this.message.set(stale ? staleVersionText('setup', stale, this.locale) : (formError ?? ''));
    }
    this.load();
  }
}
