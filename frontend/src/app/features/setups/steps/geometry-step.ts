import { DatePipe } from '@angular/common';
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
import { MatIconModule } from '@angular/material/icon';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { firstValueFrom } from 'rxjs';
import { MAX_UPLOAD_BYTES, UPLOAD_TOO_LARGE_MESSAGE } from '../../../core/api/problem';
import { ConfirmDialog, ConfirmDialogData } from '../dialogs/confirm-dialog';
import { Part, SetupStore } from '../setup.store';

/** File name extensions the API accepts (REQ-SI-010). */
export const ACCEPTED_EXTENSIONS = '.stp,.step,.igs,.iges';

const FORMAT_LABELS = { step: 'STEP', iges: 'IGES' } as const;

/**
 * Step 1 of a setup: upload the geometry, follow its import, name the parts
 * (contracts/ui-screens.md; REQ-SI-010 to REQ-SI-023).
 */
@Component({
  selector: 'app-geometry-step',
  imports: [DatePipe, MatButtonModule, MatIconModule, MatProgressBarModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './geometry-step.html',
  styleUrl: './geometry-step.scss',
})
export class GeometryStep {
  protected readonly store = inject(SetupStore);
  private readonly dialog = inject(MatDialog);
  private readonly fileInput = viewChild.required<ElementRef<HTMLInputElement>>('fileInput');

  protected readonly accept = ACCEPTED_EXTENSIONS;
  protected readonly formatLabels = FORMAT_LABELS;
  protected readonly maxUploadMb = MAX_UPLOAD_BYTES / (1024 * 1024);
  protected readonly dragging = signal(false);
  /** Why the last upload was refused; shown in the upload zone (REQ-SI-011 to REQ-SI-013). */
  protected readonly uploadError = signal('');
  /** Server reasons for refused part names, by part ID (REQ-SI-023). */
  protected readonly nameErrors = signal<Record<string, string>>({});

  protected readonly geometry = computed(() => this.store.setup()?.geometry ?? null);
  protected readonly pendingImport = computed(() => this.store.setup()?.geometry_import ?? null);
  /** No new file while one is being sent or processed, nor in a setup of someone else. */
  protected readonly locked = computed(
    () => this.store.uploading() || this.store.processing() || this.store.readOnly(),
  );
  /** The failed upload with its reason, or null (REQ-SI-016, REQ-SI-029). */
  protected readonly failedUpload = computed(() => {
    const reason = this.store.importFailure();
    return reason === null ? null : { file: this.pendingImport()?.original_filename ?? '', reason };
  });
  /** A failure is only an error while the setup has no geometry to go on with (REQ-SI-104). */
  protected readonly failureIsNote = computed(
    () => this.failedUpload() !== null && this.geometry() !== null,
  );
  /** Why the last dismissal was refused (REQ-SI-106). */
  protected readonly dismissError = signal('');
  protected readonly alert = computed(
    () =>
      this.uploadError() ||
      this.dismissError() ||
      (this.failureIsNote() ? '' : (this.store.importFailure() ?? '')),
  );

  protected browse(): void {
    this.fileInput().nativeElement.click();
  }

  protected chosen(): void {
    const input = this.fileInput().nativeElement;
    const file = input.files?.[0];
    input.value = ''; // choosing the same file again must fire "change" again
    if (file) {
      void this.upload(file);
    }
  }

  protected dragOver(event: DragEvent): void {
    event.preventDefault();
    this.dragging.set(!this.locked());
  }

  protected dropped(event: DragEvent): void {
    event.preventDefault();
    this.dragging.set(false);
    const file = event.dataTransfer?.files[0];
    if (file && !this.locked()) {
      void this.upload(file);
    }
  }

  protected async dismiss(): Promise<void> {
    this.dismissError.set('');
    const errors = await this.store.dismissImport();
    this.dismissError.set(errors?.formError ?? '');
  }

  private async upload(file: File): Promise<void> {
    if (file.size > MAX_UPLOAD_BYTES) {
      // The server would refuse it too; do not send it first (REQ-SI-013).
      this.uploadError.set(UPLOAD_TOO_LARGE_MESSAGE);
      return;
    }
    const replace = this.geometry() !== null;
    if (replace && !(await this.confirmReplace())) {
      return;
    }
    this.uploadError.set('');
    this.dismissError.set('');
    const errors = await this.store.upload(file, replace);
    this.uploadError.set(errors ? (errors.formError ?? errors.fieldErrors['file'] ?? '') : '');
  }

  private confirmReplace(): Promise<boolean | undefined> {
    return firstValueFrom(
      this.dialog
        .open<ConfirmDialog, ConfirmDialogData, boolean>(ConfirmDialog, {
          data: {
            title: 'Replace the geometry?',
            message:
              'The new file replaces the current geometry. Its parts and everything entered for its parts (names, materials, loads, contacts, mesh sizes) are removed once the new file has been processed.',
            action: 'Replace',
          },
        })
        .afterClosed(),
    );
  }

  protected async rename(part: Part, input: HTMLInputElement): Promise<void> {
    const name = input.value.trim();
    if (name === part.name) {
      input.value = part.name;
      this.setNameError(part.part_id, '');
      return;
    }
    const errors = await this.store.renamePart(part.part_id, name);
    this.setNameError(
      part.part_id,
      errors ? (errors.fieldErrors['name'] ?? errors.formError ?? '') : '',
    );
  }

  private setNameError(partId: string, message: string): void {
    this.nameErrors.update((errors) => {
      const next = { ...errors };
      if (message) {
        next[partId] = message;
      } else {
        delete next[partId];
      }
      return next;
    });
  }
}
