import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import {
  MAT_DIALOG_DATA,
  MatDialog,
  MatDialogModule,
  MatDialogRef,
} from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatRadioModule } from '@angular/material/radio';
import { MatSelectModule } from '@angular/material/select';
import { firstValueFrom } from 'rxjs';
import { ApiClient } from '../../../core/api/api-client';
import type { ApiSchemas } from '../../../core/api/api-client';
import { isForbidden, toFormErrors } from '../../../core/api/problem';
import { AuthService } from '../../../core/auth/auth.service';
import { CommitTypeahead } from '../../../core/forms/commit-typeahead';

type Account = ApiSchemas['AdminAccountView'];
type Counts = ApiSchemas['TransferCounts'];
type Selection = ApiSchemas['TransferSelection'];

/** What an administrator is about to transfer. */
export interface TransferRequest {
  /** One item, every item of a deactivated account, or every item without an owner. */
  source: Selection['source'];
  /** The source in words, e.g. `Items of Emre Example` or `Setup "O-ring seal"`. */
  what: string;
}

export interface TransferDialogData extends TransferRequest {
  /** What the opener shows is out of date: after a transfer, and after a refusal. */
  reload: () => void;
  /** Items were transferred. */
  transferred: () => void;
}

/** What a setup or material tells about its owner (REQ-AD-036). */
export interface OwnedItem {
  owner_display_name: string | null;
  /** Missing in the answer of a server from before spec 013, PR 2. */
  owner_is_active?: boolean | null;
  predefined?: boolean;
}

/**
 * Whether "Transfer ownership…" is offered for an item: its owner is deactivated or missing
 * (REQ-AD-086, REQ-AD-030). A predefined material has no owner and never gets one. The
 * caller checks the administrator role; the server decides in the end.
 */
export function offersTransfer(item: OwnedItem): boolean {
  if (item.predefined) {
    return false;
  }
  return item.owner_is_active === false
    ? true
    : item.owner_is_active == null && item.owner_display_name === null;
}

function counted(count: number, one: string): string {
  return `${count} ${one}${count === 1 ? '' : 's'}`;
}

/** "4 setups and 2 materials", "1 setup and 0 materials" (REQ-AD-083). */
export function countsInWords(counts: Counts): string {
  return `${counted(counts.setups, 'setup')} and ${counted(counts.materials, 'material')}`;
}

/**
 * Opens the transfer dialog. `reload` is called as soon as what the opener shows is out of
 * date. Resolves once the dialog is closed, with `true` if items were transferred; the
 * caller then puts the focus where it belongs (the dialog was opened from a menu or from a
 * row that may be gone, so it does not put it back itself).
 */
export async function askTransfer(
  dialog: MatDialog,
  request: TransferRequest,
  reload: () => void,
): Promise<boolean> {
  let transferred = false;
  const ref = dialog.open<TransferDialog, TransferDialogData>(TransferDialog, {
    data: { ...request, reload, transferred: () => (transferred = true) },
    restoreFocus: false,
  });
  await firstValueFrom(ref.afterClosed());
  return transferred;
}

type Only = 'all' | 'setups' | 'materials';

/**
 * "Transfer ownership" (REQ-AD-030, REQ-AD-086), for every item of a deactivated account,
 * every item without an owner, or one item. It first asks the server how many setups and
 * materials the transfer contains and states them (REQ-AD-031, REQ-AD-083); only "Transfer"
 * changes something. Afterwards it reports what was transferred.
 *
 * The server decides: its refusals are shown here (REQ-AD-032, REQ-AD-035).
 */
@Component({
  selector: 'app-transfer-dialog',
  imports: [
    CommitTypeahead,
    MatButtonModule,
    MatDialogModule,
    MatFormFieldModule,
    MatRadioModule,
    MatSelectModule,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <h2 mat-dialog-title>Transfer ownership</h2>
    <mat-dialog-content class="fields">
      <p class="what">{{ data.what }}</p>

      @if (step() === 'choose') {
        @if (!single) {
          <div class="only">
            <span id="transfer-only-label" class="group-label">What to transfer</span>
            <mat-radio-group
              aria-labelledby="transfer-only-label"
              name="only"
              [value]="only()"
              (change)="only.set($event.value)"
            >
              <mat-radio-button value="all">All items</mat-radio-button>
              <mat-radio-button value="setups">Only setups</mat-radio-button>
              <mat-radio-button value="materials">Only materials</mat-radio-button>
            </mat-radio-group>
          </div>
        }

        <mat-form-field appearance="outline" subscriptSizing="dynamic">
          <mat-label>New owner</mat-label>
          <mat-select
            appCommitTypeahead
            name="to_account_id"
            aria-describedby="transfer-message"
            [value]="owner()"
            (selectionChange)="chooseOwner($event.value)"
          >
            @for (account of candidates(); track account.account_id) {
              <mat-option [value]="account.account_id"
                >{{ account.display_name }} ({{ account.sign_in_name }})</mat-option
              >
            }
          </mat-select>
        </mat-form-field>
      }

      <!-- Always rendered, so that screen readers announce what appears in them. -->
      <p class="note" role="status">{{ note() }}</p>
      <p id="transfer-message" class="message" role="alert">
        {{ message() }}
        @if (accountsFailed()) {
          <button mat-button type="button" (click)="retryAccounts()">Try again</button>
        }
      </p>
    </mat-dialog-content>
    <mat-dialog-actions align="end">
      <!--
        The same two buttons in every step, so the focus stays on the one that was used;
        neither is disabled while a request runs, as a disabled button loses the focus.
      -->
      @if (step() !== 'done') {
        <button mat-button type="button" (click)="back()">
          {{ step() === 'choose' ? 'Cancel' : 'Back' }}
        </button>
      }
      <button mat-flat-button type="button" (click)="next()">
        {{ step() === 'choose' ? 'Continue' : step() === 'confirm' ? 'Transfer' : 'Close' }}
      </button>
    </mat-dialog-actions>
  `,
  styles: `
    .fields {
      display: flex;
      flex-direction: column;
      gap: var(--app-space-3);
      min-width: min(400px, 72vw);
      padding-top: var(--app-space-2);
    }

    .what,
    .note,
    .message {
      flex-shrink: 0;
      max-width: 44ch;
      margin: 0;
    }

    .what {
      color: var(--mat-sys-on-surface-variant);
    }

    .only {
      display: flex;
      flex-direction: column;
    }

    .group-label {
      color: var(--mat-sys-on-surface-variant);
      font: var(--mat-sys-label-large);
    }

    mat-radio-group {
      display: flex;
      flex-direction: column;
    }

    .note {
      color: var(--mat-sys-on-surface);
      font: var(--mat-sys-body-large);
    }

    .message {
      min-height: 1lh;
      color: var(--mat-sys-error);
      font: var(--mat-sys-body-medium);
    }
  `,
})
export class TransferDialog {
  protected readonly data = inject<TransferDialogData>(MAT_DIALOG_DATA);
  private readonly ref = inject<MatDialogRef<TransferDialog>>(MatDialogRef);
  private readonly api = inject(ApiClient);
  private readonly auth = inject(AuthService);

  /** One item is a setup or a material: there is nothing to limit. */
  protected readonly single = this.data.source.kind === 'item';
  protected readonly step = signal<'choose' | 'confirm' | 'done'>('choose');
  protected readonly only = signal<Only>('all');
  /** The ID of the chosen new owner; empty until one is chosen. */
  protected readonly owner = signal('');
  /** The numbers before the transfer, then what was transferred (REQ-AD-083). */
  protected readonly note = signal('');
  /** Why the server refused, or what is missing. */
  protected readonly message = signal('');
  private readonly accounts = signal<Account[]>([]);
  /** The accounts could not be loaded: no owner can be chosen until they are. */
  protected readonly accountsFailed = signal(false);
  private busy = false;

  /** Active accounts without the administrator's own (REQ-AD-035, REQ-AD-032). */
  protected readonly candidates = computed(() => {
    const own = this.auth.account()?.sign_in_name;
    return this.accounts().filter((account) => account.is_active && account.sign_in_name !== own);
  });

  constructor() {
    this.loadAccounts();
  }

  protected chooseOwner(accountId: string): void {
    this.owner.set(accountId);
    this.message.set('');
  }

  /** "Cancel" in the first step, "Back" to the choice from the stated numbers. */
  protected back(): void {
    if (this.busy) {
      return;
    }
    if (this.step() === 'choose') {
      this.ref.close();
      return;
    }
    this.message.set('');
    this.note.set('');
    this.step.set('choose');
  }

  /** "Continue" asks for the numbers, "Transfer" transfers, "Close" closes. */
  protected async next(): Promise<void> {
    if (this.busy) {
      return;
    }
    const step = this.step();
    if (step === 'done') {
      this.ref.close();
      return;
    }
    if (this.accountsFailed()) {
      // Keep "could not be loaded" and its "Try again": no owner can be chosen yet.
      return;
    }
    const to = this.candidates().find((account) => account.account_id === this.owner());
    if (!to) {
      this.message.set('Choose the new owner.');
      return;
    }
    const only = this.only();
    const selection: Selection = {
      source: this.data.source,
      // Not allowed for one item (contracts/rest-api.md).
      only: this.single || only === 'all' ? null : only,
      to_account_id: to.account_id,
    };
    this.message.set('');
    this.busy = true;
    try {
      if (step === 'choose') {
        const counts = await firstValueFrom(this.api.adminPreviewTransfer(selection));
        this.note.set(`${countsInWords(counts)} will get the owner ${to.display_name}.`);
        this.step.set('confirm');
      } else {
        const counts = await firstValueFrom(this.api.adminTransferOwnership(selection));
        this.note.set(`Transferred ${countsInWords(counts)}.`);
        this.step.set('done');
        this.data.transferred();
        this.data.reload();
      }
    } catch (error) {
      this.refused(error, step === 'confirm');
    } finally {
      this.busy = false;
    }
  }

  private refused(error: unknown, transferring: boolean): void {
    if (isForbidden(error)) {
      // The role was taken back; the app says so and shows the start page (REQ-AD-088).
      this.ref.close();
      return;
    }
    const { fieldErrors, formError } = toFormErrors(error);
    this.message.set([formError, ...Object.values(fieldErrors)].filter(Boolean).join(' '));
    this.note.set('');
    this.step.set('choose');
    // The opener showed something the server no longer has, or it would have worked.
    this.data.reload();
    if (transferring) {
      // The numbers were stated, so the accounts changed since: the new owner may be gone.
      this.loadAccounts();
    }
  }

  protected retryAccounts(): void {
    this.message.set('');
    this.loadAccounts();
  }

  private loadAccounts(): void {
    this.accountsFailed.set(false);
    this.api.adminListAccounts().subscribe({
      next: (accounts) => this.accounts.set(accounts),
      error: (error: unknown) => {
        if (isForbidden(error)) {
          this.ref.close();
        } else {
          this.accountsFailed.set(true);
          this.message.set('The accounts could not be loaded.');
        }
      },
    });
  }
}
