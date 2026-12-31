import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { Router, RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatDialog } from '@angular/material/dialog';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { firstValueFrom } from 'rxjs';
import { ApiClient } from '../../core/api/api-client';
import type { ApiSchemas } from '../../core/api/api-client';
import { NameDialog, NameDialogData } from '../setups/dialogs/name-dialog';
import { MAX_GROUP_NAME_LENGTH, nameErrors } from './group-name';

/** The groups of the user first, then all others (REQ-GR-077), and creating one (REQ-GR-001). */
@Component({
  selector: 'app-group-list',
  imports: [RouterLink, MatButtonModule, MatIconModule, MatProgressBarModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './group-list.html',
  styleUrl: './group-list.scss',
})
export class GroupList {
  private readonly api = inject(ApiClient);
  private readonly dialog = inject(MatDialog);
  private readonly router = inject(Router);

  private readonly groups = signal<ApiSchemas['GroupSummary'][] | null>(null);
  protected readonly failed = signal(false);
  protected readonly sections = computed(() => {
    const groups = this.groups();
    return (
      groups && [
        {
          title: 'My groups',
          groups: groups.filter((group) => group.i_am_member),
          none: 'You are not in any group yet. Create one, or ask a manager to add you.',
        },
        {
          title: 'Other groups',
          groups: groups.filter((group) => !group.i_am_member),
          none: 'There are no other groups.',
        },
      ]
    );
  });

  constructor() {
    this.load();
  }

  protected load(): void {
    this.failed.set(false);
    this.api.listGroups().subscribe({
      next: (groups) => this.groups.set(groups),
      error: () => this.failed.set(true),
    });
  }

  protected create(): void {
    this.dialog.open<NameDialog, NameDialogData>(NameDialog, {
      data: {
        title: 'Create group',
        action: 'Create',
        initialName: '',
        maxLength: MAX_GROUP_NAME_LENGTH,
        save: async (name) => {
          try {
            const group = await firstValueFrom(this.api.createGroup(name));
            await this.router.navigate(['/groups', group.id]);
            return null;
          } catch (error) {
            return nameErrors(error);
          }
        },
      },
    });
  }
}
