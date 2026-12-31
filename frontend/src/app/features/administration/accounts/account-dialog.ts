import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { AbstractControl, NonNullableFormBuilder, ReactiveFormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { firstValueFrom } from 'rxjs';
import { ApiClient } from '../../../core/api/api-client';
import type { ApiSchemas } from '../../../core/api/api-client';
import { isForbidden, toFormErrors } from '../../../core/api/problem';

type Account = ApiSchemas['AdminAccountView'];

export interface AccountDialogData {
  /** The account that gets a new temporary password, or null to create an account. */
  account: Account | null;
}

/** The password rules, stated below the field (REQ-AD-084, REQ-AU-052). */
export const PASSWORD_RULES =
  'At least 12 and at most 128 characters, and not the same as the sign-in name.';

function required(message: string) {
  return (control: AbstractControl<string>) => (control.value.trim() ? null : { message });
}

/**
 * "Create account" (REQ-AD-011) and "Set temporary password" (REQ-AD-012). Closes with the
 * account as the server answered it, or with nothing when the user gave up.
 *
 * The temporary password is hidden while it is typed, exists only in this form and is
 * emptied when the dialog closes; the answer of the server never contains it (REQ-AD-084).
 * The server checks the rules; its refusals are shown at the field (REQ-SI-092).
 */
@Component({
  selector: 'app-account-dialog',
  imports: [
    ReactiveFormsModule,
    MatButtonModule,
    MatDialogModule,
    MatFormFieldModule,
    MatInputModule,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <h2 mat-dialog-title>{{ data.account ? 'Set temporary password' : 'Create account' }}</h2>
    <form [formGroup]="form" (ngSubmit)="submit()" novalidate>
      <mat-dialog-content class="fields">
        @if (data.account; as account) {
          <p class="intro">
            For {{ account.display_name }} ({{ account.sign_in_name }}). Their sessions end, and
            they must choose their own password at the next sign-in.
          </p>
        } @else {
          <mat-form-field appearance="outline" hideRequiredMarker>
            <mat-label>Sign-in name</mat-label>
            <input
              matInput
              name="sign_in_name"
              formControlName="sign_in_name"
              autocomplete="off"
              autocapitalize="none"
              spellcheck="false"
              maxlength="254"
              cdkFocusInitial
              required
            />
            <mat-error>{{ message(form.controls.sign_in_name) }}</mat-error>
          </mat-form-field>

          <mat-form-field appearance="outline" hideRequiredMarker>
            <mat-label>Display name</mat-label>
            <input
              matInput
              name="display_name"
              formControlName="display_name"
              autocomplete="off"
              required
            />
            <mat-error>{{ message(form.controls.display_name) }}</mat-error>
          </mat-form-field>
        }

        <mat-form-field appearance="outline" hideRequiredMarker subscriptSizing="dynamic">
          <mat-label>Temporary password</mat-label>
          <input
            matInput
            name="temporary_password"
            formControlName="temporary_password"
            [type]="shown() ? 'text' : 'password'"
            autocomplete="new-password"
            autocapitalize="none"
            spellcheck="false"
            required
          />
          <button
            mat-button
            matSuffix
            type="button"
            class="show"
            [attr.aria-label]="shown() ? 'Hide temporary password' : 'Show temporary password'"
            (click)="shown.set(!shown())"
          >
            {{ shown() ? 'Hide' : 'Show' }}
          </button>
          <mat-hint>{{ rules }}</mat-hint>
          <mat-error>{{ message(form.controls.temporary_password) }}</mat-error>
        </mat-form-field>

        <p class="message" role="alert">{{ formMessage() }}</p>
      </mat-dialog-content>
      <mat-dialog-actions align="end">
        <button mat-button type="button" mat-dialog-close>Cancel</button>
        <button mat-flat-button type="submit" [disabled]="busy()">
          {{ data.account ? 'Set password' : 'Create' }}
        </button>
      </mat-dialog-actions>
    </form>
  `,
  styles: `
    .fields {
      display: flex;
      flex-direction: column;
      gap: var(--app-space-2);
      min-width: min(400px, 72vw);
      padding-top: var(--app-space-2);
    }

    .intro {
      max-width: 44ch;
      margin: 0 0 var(--app-space-2);
      color: var(--mat-sys-on-surface-variant);
    }

    .show {
      margin-inline-end: var(--app-space-2);
    }

    .message {
      flex-shrink: 0;
      min-height: 1lh;
      max-width: 44ch;
      margin: var(--app-space-2) 0 0;
      color: var(--mat-sys-error);
      font: var(--mat-sys-body-medium);
    }
  `,
})
export class AccountDialog {
  protected readonly data = inject<AccountDialogData>(MAT_DIALOG_DATA);
  private readonly ref = inject<MatDialogRef<AccountDialog, Account>>(MatDialogRef);
  private readonly api = inject(ApiClient);

  protected readonly rules = PASSWORD_RULES;
  protected readonly busy = signal(false);
  protected readonly formMessage = signal('');
  /** Whether the password is readable; hidden again whenever the dialog opens. */
  protected readonly shown = signal(false);

  protected readonly form = inject(NonNullableFormBuilder).group({
    sign_in_name: ['', required('Enter a sign-in name.')],
    display_name: ['', required('Enter a display name.')],
    temporary_password: [
      '',
      (control: AbstractControl<string>) =>
        control.value ? null : { message: 'Enter a temporary password.' },
    ],
  });

  constructor() {
    if (this.data.account) {
      this.form.controls.sign_in_name.disable();
      this.form.controls.display_name.disable();
    }
    // The password does not outlive the dialog, however it closes (REQ-AD-084).
    this.ref
      .beforeClosed()
      .pipe(takeUntilDestroyed())
      .subscribe(() => {
        this.shown.set(false);
        this.form.reset();
      });
  }

  /** The sentence under a field: what the server said, or the client-side check. */
  protected message(control: AbstractControl): string {
    const errors = control.errors ?? {};
    return String(errors['server'] ?? errors['message'] ?? '');
  }

  protected async submit(): Promise<void> {
    if (this.busy()) {
      return;
    }
    this.formMessage.set('');
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    const value = this.form.getRawValue();
    const password = { temporary_password: value.temporary_password };
    const account = this.data.account;
    this.busy.set(true);
    try {
      const saved = await firstValueFrom(
        account
          ? this.api.adminSetTemporaryPassword(account.account_id, password)
          : this.api.adminCreateAccount({
              sign_in_name: value.sign_in_name.trim(),
              display_name: value.display_name.trim(),
              ...password,
            }),
      );
      this.ref.close(saved);
    } catch (error) {
      if (isForbidden(error)) {
        // The role was taken back; the app says so and shows the start page (REQ-AD-088).
        this.ref.close();
        return;
      }
      this.showRefusal(error);
    } finally {
      this.busy.set(false);
    }
  }

  private showRefusal(error: unknown): void {
    const { fieldErrors, formError } = toFormErrors(error);
    const unmatched: string[] = [];
    for (const [field, message] of Object.entries(fieldErrors)) {
      const control = this.form.get(field);
      if (control?.enabled) {
        control.setErrors({ ...control.errors, server: message });
        control.markAsTouched();
      } else {
        unmatched.push(message);
      }
    }
    this.formMessage.set([formError, ...unmatched].filter(Boolean).join(' '));
  }
}
