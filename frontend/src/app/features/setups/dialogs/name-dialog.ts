import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import type { FormErrors, StaleVersion } from '../../../core/api/problem';
import { StaleVersionBanner } from '../../shared/stale-version-banner/stale-version-banner';

export interface NameDialogData {
  title: string;
  /** Label of the confirming button, e.g. "Create". */
  action: string;
  initialName: string;
  /** Saves the name; resolves to null on success or to the messages to show. */
  save: (name: string) => Promise<FormErrors | null>;
  /**
   * Called after the dialog has closed because the setup was changed in the meantime and the
   * user wants to see it as it is now (REQ-GR-075).
   */
  reload?: () => void;
  /** Shows what was changed in the meantime, over this dialog (REQ-CH-074). */
  showChanges?: () => void;
}

export const MAX_NAME_LENGTH = 100;

/** Asks for a setup name. Stays open until the name was saved (REQ-SI-003). */
@Component({
  selector: 'app-name-dialog',
  imports: [
    ReactiveFormsModule,
    MatButtonModule,
    MatDialogModule,
    MatFormFieldModule,
    MatInputModule,
    StaleVersionBanner,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <h2 mat-dialog-title>{{ data.title }}</h2>
    <form [formGroup]="form" (ngSubmit)="submit()" novalidate>
      <mat-dialog-content>
        <mat-form-field appearance="outline" hideRequiredMarker class="field">
          <mat-label>Name</mat-label>
          <input matInput formControlName="name" [maxlength]="maxLength" cdkFocusInitial required />
          @if (form.controls.name.hasError('required') || form.controls.name.hasError('blank')) {
            <mat-error>Enter a name.</mat-error>
          } @else if (form.controls.name.hasError('server')) {
            <mat-error>{{ form.controls.name.getError('server') }}</mat-error>
          }
        </mat-form-field>
        @if (stale(); as stale) {
          <app-stale-version-banner
            item="setup"
            [stale]="stale"
            (discard)="discard()"
            (showChanges)="data.showChanges?.()"
          />
        }
        <p class="message" role="alert">{{ message() }}</p>
      </mat-dialog-content>
      <mat-dialog-actions align="end">
        <button mat-button type="button" mat-dialog-close>Cancel</button>
        <button mat-flat-button type="submit" [disabled]="busy()">{{ data.action }}</button>
      </mat-dialog-actions>
    </form>
  `,
  styles: `
    .field {
      width: 100%;
      min-width: min(360px, 70vw);
      margin-top: var(--app-space-2);
    }

    .message {
      min-height: 1lh;
      margin: 0;
      color: var(--mat-sys-error);
      font: var(--mat-sys-body-medium);
    }
  `,
})
export class NameDialog {
  protected readonly data = inject<NameDialogData>(MAT_DIALOG_DATA);
  private readonly ref = inject<MatDialogRef<NameDialog, boolean>>(MatDialogRef);

  protected readonly maxLength = MAX_NAME_LENGTH;
  protected readonly busy = signal(false);
  protected readonly message = signal('');
  protected readonly stale = signal<StaleVersion | null>(null);
  protected readonly form = inject(NonNullableFormBuilder).group({
    name: [
      this.data.initialName,
      [Validators.required, (c: { value: string }) => (c.value.trim() ? null : { blank: true })],
    ],
  });

  protected async submit(): Promise<void> {
    if (this.busy()) {
      return;
    }
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    this.busy.set(true);
    this.message.set('');
    this.stale.set(null);
    const errors = await this.data.save(this.form.controls.name.value.trim());
    this.busy.set(false);
    if (errors === null) {
      this.ref.close(true);
      return;
    }
    if (errors.stale) {
      this.stale.set(errors.stale);
      return;
    }
    if (errors.fieldErrors['name']) {
      this.form.controls.name.setErrors({ server: errors.fieldErrors['name'] });
      this.form.controls.name.markAsTouched();
    }
    this.message.set(errors.formError ?? '');
  }

  protected discard(): void {
    this.ref.close(false);
    this.data.reload?.();
  }
}
