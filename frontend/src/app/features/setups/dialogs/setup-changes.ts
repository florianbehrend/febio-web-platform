import { MatDialog } from '@angular/material/dialog';
import { ApiClient } from '../../../core/api/api-client';
import { openHistory } from '../../shared/history-panel/history-panel';

/** The changes made to a setup after the version the user has seen (REQ-CH-074). */
export function openSetupChanges(
  dialog: MatDialog,
  api: ApiClient,
  setupId: string,
  afterVersion: number,
): void {
  openHistory(dialog, {
    heading: 'Changes since you opened this setup',
    partial: true,
    load: (cursor) => api.listSetupHistory(setupId, { cursor, afterVersion }),
  });
}
