import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  computed,
  inject,
  signal,
  viewChild,
} from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatDialog } from '@angular/material/dialog';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { ApiClient } from '../../../core/api/api-client';
import type { ApiSchemas } from '../../../core/api/api-client';
import { isForbidden } from '../../../core/api/problem';
import { TransferRequest, askTransfer } from './transfer-dialog';

type Overview = ApiSchemas['OwnershipOverview'];

/** One line of the table: a deactivated owner, or the items without an owner. */
interface Row {
  /** Tells the rows apart and names the header cell that describes the row's action. */
  id: string;
  owner: string;
  deactivated: boolean;
  setups: number;
  materials: number;
  request: TransferRequest;
}

/**
 * "Ownership": the setups and materials without an active owner, by owner, and their
 * transfer to an active account (REQ-AD-033, REQ-AD-086). Items of active owners are not
 * listed and cannot be transferred (REQ-AD-030).
 */
@Component({
  selector: 'app-administration-ownership',
  imports: [MatButtonModule, MatProgressBarModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './ownership.html',
  styleUrl: './ownership.scss',
})
export class Ownership {
  private readonly api = inject(ApiClient);
  private readonly dialog = inject(MatDialog);
  private readonly heading = viewChild.required<ElementRef<HTMLElement>>('heading');

  protected readonly overview = signal<Overview | null>(null);
  protected readonly failed = signal(false);

  protected readonly rows = computed<Row[] | null>(() => {
    const overview = this.overview();
    if (!overview) {
      return null;
    }
    const rows: Row[] = overview.deactivated_owners.map((owner) => ({
      id: owner.account_id,
      owner: owner.display_name,
      deactivated: true,
      setups: owner.setups,
      materials: owner.materials,
      request: {
        source: { kind: 'account', account_id: owner.account_id },
        what: `Items of ${owner.display_name}`,
      },
    }));
    const { setups, materials } = overview.without_owner;
    if (setups + materials > 0) {
      rows.push({
        id: 'none',
        owner: 'No owner',
        deactivated: false,
        setups,
        materials,
        request: { source: { kind: 'no_owner' }, what: 'Items without an owner' },
      });
    }
    return rows;
  });

  constructor() {
    this.load();
  }

  protected load(): void {
    this.failed.set(false);
    this.api.adminOwnershipOverview().subscribe({
      next: (overview) => this.overview.set(overview),
      error: (error: unknown) => {
        // The numbers shown before are out of date: no row may offer a transfer from them.
        this.overview.set(null);
        // 403: the role was taken back; the app says so and shows the start page (REQ-AD-088).
        this.failed.set(!isForbidden(error));
      },
    });
  }

  /** `opener` is the button of the row; the focus goes back to it if nothing was transferred. */
  protected async transfer(row: Row, opener: { focus(): void }): Promise<void> {
    const transferred = await askTransfer(this.dialog, row.request, () => this.load());
    if (transferred) {
      // The row is gone or has other numbers now.
      this.heading().nativeElement.focus();
    } else {
      opener.focus();
    }
  }
}
