import { DatePipe } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  LOCALE_ID,
  computed,
  inject,
  signal,
  viewChild,
} from '@angular/core';
import { Router, RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatDialog } from '@angular/material/dialog';
import { MatIconModule } from '@angular/material/icon';
import { MatMenuModule } from '@angular/material/menu';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatSlideToggleModule } from '@angular/material/slide-toggle';
import { firstValueFrom } from 'rxjs';
import { ApiClient } from '../../../core/api/api-client';
import type { ApiSchemas } from '../../../core/api/api-client';
import { isForbidden, toFormErrors } from '../../../core/api/problem';
import {
  StaleItemError,
  outcomeUnknown,
  versionAfterLostAnswer,
} from '../../../core/api/version-check';
import { AuthService } from '../../../core/auth/auth.service';
import { askTransfer, offersTransfer } from '../../administration/ownership/transfer-dialog';
import { visibleItems } from '../../shared/own-items';
import { OwnerLabel } from '../../shared/owner-label/owner-label';
import { askShare } from '../../shared/share-dialog/share-dialog';
import { staleVersionText } from '../../shared/stale-version-banner/stale-version-text';
import { ConfirmDialog, ConfirmDialogData } from '../dialogs/confirm-dialog';
import { NameDialog, NameDialogData } from '../dialogs/name-dialog';

type SetupSummary = ApiSchemas['SetupSummary'];

/**
 * The list of simulation setups (REQ-SI-001, REQ-SI-002, REQ-SI-006) with their owners
 * (REQ-OW-032, REQ-OW-035, REQ-OW-036). An administrator can transfer a setup whose owner
 * is deactivated or missing (REQ-AD-086). The setups shared with a group of the user are listed
 * with their own; the owner shares a setup from its row (REQ-GR-070 to REQ-GR-073).
 */
@Component({
  selector: 'app-setup-list',
  imports: [
    DatePipe,
    RouterLink,
    MatButtonModule,
    MatIconModule,
    MatMenuModule,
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
  private readonly auth = inject(AuthService);
  private readonly heading = viewChild.required<ElementRef<HTMLElement>>('heading');

  protected readonly setups = signal<SetupSummary[] | null>(null);
  protected readonly failed = signal(false);
  protected readonly message = signal('');
  /** "Show everyone's": off shows own and shared setups and those without an owner. */
  protected readonly showEveryone = signal(false);
  protected readonly visible = computed(() => {
    const setups = this.setups();
    return setups && visibleItems(setups, this.showEveryone());
  });
  /** No setup of the user's own is listed (REQ-OW-036). */
  protected readonly noOwnItems = computed(
    () => !this.showEveryone() && !(this.setups() ?? []).some((setup) => setup.owned_by_me),
  );

  /** Raised by each `load()`: the answer to an earlier one is out of date. */
  private loads = 0;

  constructor() {
    this.load();
  }

  /** "Transfer ownership…" is for an administrator and a setup without an active owner. */
  protected transferOffered(setup: SetupSummary): boolean {
    return this.auth.isAdministrator() && offersTransfer(setup);
  }

  /**
   * Give one setup a new owner (REQ-AD-086). `opener` is the menu button of the row; after a
   * transfer the menu is gone with its only entry, so the focus goes to the heading.
   */
  protected async transfer(setup: SetupSummary, opener: { focus(): void }): Promise<void> {
    const transferred = await askTransfer(
      this.dialog,
      {
        source: { kind: 'item', item_kind: 'setup', item_id: setup.setup_id },
        what: `Setup "${setup.name}"`,
      },
      () => this.load(),
    );
    if (transferred) {
      this.heading().nativeElement.focus();
    } else {
      opener.focus();
    }
  }

  protected load(): void {
    this.failed.set(false);
    const load = ++this.loads;
    this.api.listSetups().subscribe({
      next: (setups) => load === this.loads && this.setups.set(setups),
      error: () => load === this.loads && this.failed.set(true),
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

  /** Show what a rename made at once: the next action needs its version (REQ-GR-083). */
  private renamed({ setup_id, name, version }: ApiSchemas['SetupDetail']): void {
    this.setups.update(
      (setups) =>
        setups &&
        setups.map((row) => (row.setup_id === setup_id ? { ...row, name, version } : row)),
    );
  }

  protected rename(setup: SetupSummary): void {
    let version = setup.version;
    let lostAnswer = false;
    this.dialog.open<NameDialog, NameDialogData>(NameDialog, {
      data: {
        title: 'Rename setup',
        action: 'Rename',
        initialName: setup.name,
        save: async (name) => {
          try {
            if (lostAnswer) {
              const current = await firstValueFrom(this.api.getSetup(setup.setup_id));
              version = versionAfterLostAnswer(current, version, this.auth.account()?.display_name);
              lostAnswer = false;
            }
            const answer = await firstValueFrom(
              this.api.renameSetup(setup.setup_id, version, name),
            );
            this.renamed(answer.body);
            this.load();
            return null;
          } catch (error) {
            if (error instanceof StaleItemError) {
              return error.toFormErrors();
            }
            lostAnswer ||= outcomeUnknown(error);
            if (isForbidden(error)) {
              // The setup has another owner now: show it as it is (REQ-OW-034).
              this.load();
            }
            return toFormErrors(error);
          }
        },
        reload: () => this.load(),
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

  /** Choose the groups whose members may change the setup (REQ-GR-073). */
  protected async share(setup: SetupSummary): Promise<void> {
    const sent = await askShare(this.dialog, {
      name: setup.name,
      sharedWith: setup.shared_with,
      share: (groupId) => this.api.shareSetup(setup.setup_id, groupId),
      unshare: (groupId) => this.api.unshareSetup(setup.setup_id, groupId),
    });
    if (sent) {
      this.load();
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
