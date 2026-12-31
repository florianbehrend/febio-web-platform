import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  Injector,
  afterNextRender,
  computed,
  effect,
  inject,
  signal,
  viewChild,
} from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatDialog } from '@angular/material/dialog';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { Observable, firstValueFrom, forkJoin, map } from 'rxjs';
import { ApiClient } from '../../core/api/api-client';
import type { ApiSchemas } from '../../core/api/api-client';
import { isNotFound, toFormErrors } from '../../core/api/problem';
import { NotFound } from '../../pages/not-found/not-found';
import { ConfirmDialog, ConfirmDialogData } from '../setups/dialogs/confirm-dialog';
import { NameDialog, NameDialogData } from '../setups/dialogs/name-dialog';
import { OwnerLabel } from '../shared/owner-label/owner-label';
import { askPick } from '../shared/pick-dialog/pick-dialog';
import { MAX_GROUP_NAME_LENGTH, nameErrors } from './group-name';

type Group = ApiSchemas['GroupDetail'];
type Member = ApiSchemas['GroupMember'];
type Setup = ApiSchemas['SetupSummary'];

/**
 * One group: its members, the setups shared with it, and what the user may do with it
 * (REQ-GR-078 to REQ-GR-081). The server decides; after every answer the page is read again,
 * so it shows the group as it is, also after a refusal.
 */
@Component({
  selector: 'app-group-page',
  imports: [RouterLink, MatButtonModule, MatIconModule, MatProgressBarModule, NotFound, OwnerLabel],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './group-page.html',
  styleUrl: './group-page.scss',
})
export class GroupPage {
  private readonly api = inject(ApiClient);
  private readonly dialog = inject(MatDialog);
  private readonly router = inject(Router);
  private readonly injector = inject(Injector);
  private readonly params = toSignal(inject(ActivatedRoute).paramMap, { requireSync: true });
  private readonly heading = viewChild<ElementRef<HTMLElement>>('heading');

  private readonly groupId = computed(() => this.params().get('groupId') ?? '');
  protected readonly group = signal<Group | null>(null);
  private readonly setups = signal<Setup[]>([]);
  protected readonly shared = computed(() =>
    this.setups().filter((setup) => isSharedWith(setup, this.groupId())),
  );
  protected readonly failed = signal(false);
  protected readonly notFound = signal(false);
  protected readonly message = signal('');
  private busy = false;
  /** Raised by each `load()`: the answer to an earlier one is out of date. */
  private loads = 0;

  constructor() {
    effect(() => {
      this.groupId();
      this.group.set(null);
      this.notFound.set(false);
      this.message.set('');
      this.load();
    });
  }

  protected load(): void {
    this.failed.set(false);
    const load = ++this.loads;
    forkJoin([this.api.getGroup(this.groupId()), this.api.listSetups()]).subscribe({
      next: ([group, setups]) => {
        if (load === this.loads) {
          this.setups.set(setups);
          this.group.set(group);
        }
      },
      error: (error: unknown) => {
        if (load === this.loads) {
          this.notFound.set(isNotFound(error));
          this.failed.set(!isNotFound(error));
        }
      },
    });
  }

  protected managerAction(member: Member): string {
    return member.manager ? 'Remove as manager' : 'Make manager';
  }

  protected setManager(group: Group, member: Member): Promise<boolean> {
    return this.send(this.api.setGroupManager(group.id, member.account_id, !member.manager));
  }

  protected async removeMember(group: Group, member: Member): Promise<void> {
    if (await this.send(this.api.removeGroupMember(group.id, member.account_id))) {
      this.focusHeading();
    }
  }

  protected async stopSharing(group: Group, setup: Setup): Promise<void> {
    if (await this.send(this.api.unshareSetup(setup.setup_id, group.id))) {
      this.focusHeading();
    }
  }

  /** Every member may leave; the last manager is refused (REQ-GR-006, REQ-GR-007). */
  protected async leave(group: Group): Promise<void> {
    const me = group.members.find((member) => member.me);
    const confirmed = await this.confirm({
      title: `Leave “${group.name}”?`,
      message:
        'You will no longer be able to change the setups that others share with it. Only a manager of the group can add you again.',
      action: 'Leave group',
    });
    if (confirmed && me && (await this.send(this.api.removeGroupMember(group.id, me.account_id)))) {
      this.focusHeading();
    }
  }

  protected rename(group: Group): void {
    this.dialog.open<NameDialog, NameDialogData>(NameDialog, {
      data: {
        title: 'Rename group',
        action: 'Rename',
        initialName: group.name,
        maxLength: MAX_GROUP_NAME_LENGTH,
        save: async (name) => {
          try {
            await firstValueFrom(this.api.renameGroup(group.id, name));
            this.load();
            return null;
          } catch (error) {
            return nameErrors(error);
          }
        },
      },
    });
  }

  /** Says how many setups lose the sharing before the group is deleted (REQ-GR-079). */
  protected async remove(group: Group): Promise<void> {
    let count: number;
    try {
      const setups = await firstValueFrom(this.api.listSetups());
      count = setups.filter((setup) => isSharedWith(setup, group.id)).length;
    } catch (error) {
      this.message.set(toFormErrors(error).formError ?? '');
      return;
    }
    const confirmed = await this.confirm({
      title: `Delete “${group.name}”?`,
      message: `${count} ${count === 1 ? 'setup' : 'setups'} will no longer be shared with it. The items themselves are not deleted.`,
      action: 'Delete',
    });
    if (!confirmed) {
      return;
    }
    this.message.set('');
    try {
      await firstValueFrom(this.api.deleteGroup(group.id));
      await this.router.navigate(['/groups']);
    } catch (error) {
      this.message.set(toFormErrors(error).formError ?? '');
      this.load();
    }
  }

  /** Active accounts that are not members yet (REQ-GR-081). */
  protected async addMembers(group: Group): Promise<void> {
    const members = new Set(group.members.map((member) => member.account_id));
    const sent = await askPick(this.dialog, {
      title: `Add members to “${group.name}”`,
      search: 'Search by name',
      action: 'Add',
      load: () =>
        this.api.listAccounts().pipe(
          map((accounts) => ({
            items: accounts
              .filter((account) => !members.has(account.id))
              .map((account) => ({ id: account.id, name: account.display_name })),
            none: 'Everyone is a member of this group already.',
          })),
        ),
      apply: (accountId) => this.api.addGroupMember(group.id, accountId),
    });
    if (sent) {
      this.load();
    }
  }

  /** The user's own setups that are not shared with the group yet (REQ-GR-080). */
  protected async share(group: Group): Promise<void> {
    const sent = await askPick(this.dialog, {
      title: `Share with “${group.name}”`,
      search: 'Search setups by name',
      action: 'Share selected',
      load: () =>
        this.api.listSetups().pipe(
          map((setups) => {
            const own = setups.filter((setup) => setup.owned_by_me);
            return {
              items: own
                .filter((setup) => !isSharedWith(setup, group.id))
                .map((setup) => ({ id: setup.setup_id, name: setup.name })),
              none: own.length
                ? 'All your setups are shared with this group already.'
                : 'You own no setups yet.',
            };
          }),
        ),
      apply: (setupId) => this.api.shareSetup(setupId, group.id),
    });
    if (sent) {
      this.load();
    }
  }

  private async confirm(data: ConfirmDialogData): Promise<boolean> {
    const ref = this.dialog.open<ConfirmDialog, ConfirmDialogData, boolean>(ConfirmDialog, {
      data,
    });
    return (await firstValueFrom(ref.afterClosed())) === true;
  }

  /** Send one change, show why it was refused, and read the page again. */
  private async send(request: Observable<unknown>): Promise<boolean> {
    if (this.busy) {
      return false;
    }
    this.busy = true;
    this.message.set('');
    try {
      await firstValueFrom(request);
      return true;
    } catch (error) {
      this.message.set(toFormErrors(error).formError ?? '');
      return false;
    } finally {
      this.busy = false;
      this.load();
    }
  }

  /** The button that was used goes away with its row. */
  private focusHeading(): void {
    afterNextRender(() => this.heading()?.nativeElement.focus(), { injector: this.injector });
  }
}

function isSharedWith(setup: Setup, groupId: string): boolean {
  return setup.shared_with.some((group) => group.id === groupId);
}
