import { DatePipe, formatDate } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  LOCALE_ID,
  computed,
  inject,
  signal,
} from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatDialog } from '@angular/material/dialog';
import { MatIconModule } from '@angular/material/icon';
import { MatMenuModule, MatMenuTrigger } from '@angular/material/menu';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { Observable, firstValueFrom } from 'rxjs';
import { ApiClient } from '../../../core/api/api-client';
import type { ApiSchemas } from '../../../core/api/api-client';
import { isForbidden, toFormErrors } from '../../../core/api/problem';
import { AuthService } from '../../../core/auth/auth.service';
import { ConfirmDialog, ConfirmDialogData } from '../../setups/dialogs/confirm-dialog';
import { AccountDialog, AccountDialogData } from './account-dialog';

type Account = ApiSchemas['AdminAccountView'];

/** Why an action is not offered (contracts/ui-screens.md; REQ-AD-014, REQ-AD-004, REQ-AD-003). */
export const OWN_ACCOUNT = 'This is your own account.';
export const LAST_ADMINISTRATOR =
  'The platform needs at least one active administrator whose password is not temporary.';
export const DEACTIVATED = 'A deactivated account cannot be an administrator. Reactivate it first.';

/** One entry of the menu of a row. */
interface RowAction {
  label: string;
  /** Why the server would refuse it; the action is then disabled with this description. */
  refused: string | null;
  run: (trigger: MatMenuTrigger) => Promise<void>;
}

interface Row {
  account: Account;
  own: boolean;
  actions: RowAction[];
}

/**
 * "Accounts": the accounts of the platform and what an administrator may do with them
 * (REQ-AD-082 to REQ-AD-084). The server decides; what it would refuse for the own account
 * or the last administrator is disabled here with the reason.
 */
@Component({
  selector: 'app-administration-accounts',
  imports: [DatePipe, MatButtonModule, MatIconModule, MatMenuModule, MatProgressBarModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './accounts.html',
  styleUrl: './accounts.scss',
})
export class Accounts {
  private readonly api = inject(ApiClient);
  private readonly auth = inject(AuthService);
  private readonly dialog = inject(MatDialog);
  private readonly locale = inject(LOCALE_ID);

  protected readonly accounts = signal<Account[] | null>(null);
  protected readonly failed = signal(false);
  /** A refusal of the server, shown where the actions are. */
  protected readonly message = signal('');
  /** What the last action did. */
  protected readonly done = signal('');

  protected readonly rows = computed<Row[] | null>(() => {
    const accounts = this.accounts();
    if (!accounts) {
      return null;
    }
    const ownName = this.auth.account()?.sign_in_name;
    // One who must still change a temporary password does not count (REQ-AD-004). If
    // nobody counts, every administrator is "the last one": the server refuses each too.
    const remaining = accounts.filter(
      (a) => a.is_active && a.is_administrator && !a.must_change_password,
    );
    return accounts.map((account) => {
      const own = account.sign_in_name === ownName;
      const last =
        account.is_active &&
        account.is_administrator &&
        remaining.every((a) => a.account_id === account.account_id);
      return { account, own, actions: this.actionsFor(account, own, last) };
    });
  });

  constructor() {
    this.load();
  }

  protected load(): void {
    this.failed.set(false);
    this.api.adminListAccounts().subscribe({
      next: (accounts) => this.accounts.set(accounts),
      // 403: the role was taken back; the app says so and shows the start page (REQ-AD-088).
      error: (error: unknown) => this.failed.set(!isForbidden(error)),
    });
  }

  protected async create(): Promise<void> {
    const created = await this.askPassword(null, null);
    if (created) {
      this.done.set(`Account created. ${this.tell(created)}`);
    }
  }

  protected runAction(action: RowAction, trigger: MatMenuTrigger): void {
    // A disabled action stays reachable so that its reason can be read; it does nothing.
    if (!action.refused) {
      void action.run(trigger);
    }
  }

  private actionsFor(account: Account, own: boolean, last: boolean): RowAction[] {
    const name = account.display_name;
    const id = account.account_id;
    return [
      {
        label: 'Set temporary password',
        refused: own ? OWN_ACCOUNT : null,
        run: async (trigger) => {
          const changed = await this.askPassword(account, trigger);
          if (changed) {
            this.done.set(`Temporary password set. ${this.tell(changed)}`);
          }
        },
      },
      account.is_active
        ? {
            label: 'Deactivate',
            refused: own ? OWN_ACCOUNT : last ? LAST_ADMINISTRATOR : null,
            run: (trigger) =>
              this.change(this.api.adminDeactivateAccount(id), `${name} is deactivated.`, trigger, {
                title: 'Deactivate account',
                message:
                  `Deactivate ${name}? Their sessions end and they can no longer sign in.` +
                  (account.is_administrator ? ' Their administrator role is removed.' : ''),
                action: 'Deactivate',
              }),
          }
        : {
            label: 'Reactivate',
            refused: null,
            run: (trigger) =>
              this.change(this.api.adminReactivateAccount(id), `${name} is active again.`, trigger),
          },
      account.is_administrator
        ? {
            label: 'Remove administrator role',
            refused: last ? LAST_ADMINISTRATOR : null,
            run: (trigger) =>
              this.change(
                this.api.adminRevokeAdministrator(id),
                `${name} is no longer an administrator.`,
                trigger,
                {
                  title: 'Remove administrator role',
                  message: `Remove the administrator role from ${name}?`,
                  action: 'Remove role',
                },
              ),
          }
        : {
            label: 'Make administrator',
            refused: account.is_active ? null : DEACTIVATED,
            run: (trigger) =>
              this.change(
                this.api.adminGrantAdministrator(id),
                `${name} is an administrator now.`,
                trigger,
              ),
          },
    ];
  }

  /** The sentence for the person who passes the temporary password on (REQ-AD-023). */
  private tell(account: Account): string {
    const until = account.temporary_password_expires_at;
    return (
      `Tell ${account.display_name} the temporary password; they must change it` +
      (until ? ` by ${formatDate(until, 'medium', this.locale)}.` : '.')
    );
  }

  /**
   * Opens the dialog for a new account (`null`) or a new temporary password. `trigger` is the
   * menu button of the row the dialog was opened from; the focus goes back to it.
   */
  private async askPassword(
    account: Account | null,
    trigger: MatMenuTrigger | null,
  ): Promise<Account | undefined> {
    this.message.set('');
    this.done.set('');
    const saved = await firstValueFrom(
      this.dialog
        .open<AccountDialog, AccountDialogData, Account>(AccountDialog, {
          data: { account },
          // From a menu the focus would go back to the item, which is gone by then.
          restoreFocus: trigger === null,
        })
        .afterClosed(),
    );
    trigger?.focus();
    if (saved) {
      this.show(saved);
    }
    return saved;
  }

  /** One change of an account, after a confirmation where the contract asks for one. */
  private async change(
    request: Observable<Account>,
    done: string,
    trigger: MatMenuTrigger,
    confirm?: ConfirmDialogData,
  ): Promise<void> {
    this.message.set('');
    this.done.set('');
    if (confirm) {
      const confirmed = await firstValueFrom(
        this.dialog
          .open<ConfirmDialog, ConfirmDialogData, boolean>(ConfirmDialog, {
            data: confirm,
            restoreFocus: false,
          })
          .afterClosed(),
      );
      trigger.focus();
      if (!confirmed) {
        return;
      }
    }
    try {
      this.show(await firstValueFrom(request));
      this.done.set(done);
    } catch (error) {
      if (isForbidden(error)) {
        return; // REQ-AD-088: handled for the whole app.
      }
      this.message.set(toFormErrors(error).formError ?? '');
      // The list was not what the server has, or the change would have worked.
      this.load();
    }
  }

  /** Puts an account as the server answered it into the list, ordered by sign-in name. */
  private show(account: Account): void {
    this.accounts.update((accounts) =>
      [...(accounts ?? []).filter((a) => a.account_id !== account.account_id), account].sort(
        (a, b) => a.sign_in_name.localeCompare(b.sign_in_name),
      ),
    );
  }
}
