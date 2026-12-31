import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, inject, signal, viewChild } from '@angular/core';
import {
  AbstractControl,
  FormControl,
  FormGroupDirective,
  NgForm,
  NonNullableFormBuilder,
  ReactiveFormsModule,
  ValidationErrors,
  ValidatorFn,
  Validators,
} from '@angular/forms';
import { ActivatedRoute, Router } from '@angular/router';
import { ErrorStateMatcher } from '@angular/material/core';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { AuthService } from '../../core/auth/auth.service';
import { safeReturnUrl } from '../../core/auth/return-url';
import { tooManyAttemptsMessageFor } from '../../core/auth/retry-after-message';
import { SIGN_IN_MESSAGES } from '../sign-in/sign-in';

/** Texts from contracts/ui-screens.md (REQ-AU-037). */
export const CHANGE_PASSWORD_MESSAGES = {
  changed:
    'Your password has been changed. You stay signed in here; other devices have been signed out.',
  currentIncorrect: 'The current password is incorrect.',
  mismatch: 'The passwords do not match.',
  /** Why a user who must change the password sees only this page (spec 013, REQ-AD-085). */
  setByAdministrator:
    'Your password was set by an administrator. Choose your own password to continue.',
} as const;

/** Group validator: the repeated new password must equal the new password. */
export const passwordsMatch: ValidatorFn = (group: AbstractControl): ValidationErrors | null => {
  const next = group.get('newPassword')?.value as string | undefined;
  const repeat = group.get('repeatPassword')?.value as string | undefined;
  return repeat && next !== repeat ? { mismatch: true } : null;
};

/** Shows the group's "mismatch" error on the repeat field. */
class RepeatErrorStateMatcher implements ErrorStateMatcher {
  isErrorState(control: FormControl | null, form: FormGroupDirective | NgForm | null): boolean {
    const shown = !!control && (control.touched || !!form?.submitted);
    return shown && (control.invalid || !!form?.hasError('mismatch'));
  }
}

interface FieldErrorBody {
  errors?: { field: string; message: string }[];
}

/**
 * The change-password screen (REQ-AU-037). The server checks the password rules.
 *
 * For an account whose password was set by an administrator it is the only page: it says
 * why, and after the change it shows the page the user asked for (REQ-AD-085, REQ-AU-031).
 */
@Component({
  selector: 'app-change-password',
  imports: [
    ReactiveFormsModule,
    MatButtonModule,
    MatCardModule,
    MatFormFieldModule,
    MatInputModule,
    MatProgressBarModule,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './change-password.html',
  styleUrl: './change-password.scss',
})
export class ChangePassword {
  protected readonly auth = inject(AuthService);
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);
  private readonly formDirective = viewChild.required(FormGroupDirective);

  readonly form = inject(NonNullableFormBuilder).group(
    {
      currentPassword: ['', [Validators.required, Validators.maxLength(1024)]],
      newPassword: ['', [Validators.required, Validators.maxLength(1024)]],
      repeatPassword: ['', [Validators.required]],
    },
    { validators: passwordsMatch },
  );
  readonly repeatMatcher = new RepeatErrorStateMatcher();
  readonly messages = CHANGE_PASSWORD_MESSAGES;
  readonly busy = signal(false);
  readonly message = signal('');
  readonly ruleMessage = signal('');

  async submit(): Promise<void> {
    if (this.busy()) {
      return;
    }
    this.message.set('');
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    const { currentPassword, newPassword } = this.form.getRawValue();
    const mustChange = this.auth.mustChangePassword();
    this.busy.set(true);
    try {
      await this.auth.changePassword(currentPassword, newPassword);
      this.formDirective().resetForm();
      this.message.set(CHANGE_PASSWORD_MESSAGES.changed);
      if (mustChange) {
        // The page the user asked for before the change was required (REQ-AD-085).
        const returnUrl = this.route.snapshot.queryParamMap.get('returnUrl');
        await this.router.navigateByUrl(safeReturnUrl(returnUrl, this.router));
      }
    } catch (error) {
      this.showRefusal(error);
    } finally {
      this.busy.set(false);
    }
  }

  private showRefusal(error: unknown): void {
    const status = error instanceof HttpErrorResponse ? error.status : 0;
    if (status === 401) {
      // The interceptor shows the sign-in screen (REQ-AU-032).
      return;
    }
    if (status === 422) {
      const body = (error as HttpErrorResponse).error as FieldErrorBody | null;
      const rule = body?.errors?.find((e) => e.field === 'new_password')?.message;
      if (rule) {
        this.ruleMessage.set(rule);
        const control = this.form.controls.newPassword;
        control.setErrors({ ...control.errors, server: true });
        control.markAsTouched();
        return;
      }
    }
    this.message.set(
      status === 403
        ? CHANGE_PASSWORD_MESSAGES.currentIncorrect
        : status === 429
          ? tooManyAttemptsMessageFor(error as HttpErrorResponse)
          : SIGN_IN_MESSAGES.unavailable,
    );
  }
}
