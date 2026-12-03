import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, inject, signal, viewChild } from '@angular/core';
import {
  FormGroupDirective,
  NonNullableFormBuilder,
  ReactiveFormsModule,
  Validators,
} from '@angular/forms';
import { ActivatedRoute, Router } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { AuthService } from '../../core/auth/auth.service';
import { safeReturnUrl } from '../../core/auth/return-url';
import { tooManyAttemptsMessageFor } from '../../core/auth/retry-after-message';

/** Plain-language reasons for a refused sign-in (contracts/ui-screens.md, REQ-AU-036). */
export const SIGN_IN_MESSAGES = {
  wrongCredentials: 'The sign-in name or password is incorrect.',
  blocked: 'The request was blocked. Reload the page and try again.',
  unavailable: 'The service is temporarily unavailable. Try again later.',
} as const;

function refusalMessage(error: unknown): string {
  if (!(error instanceof HttpErrorResponse)) {
    return SIGN_IN_MESSAGES.unavailable;
  }
  switch (error.status) {
    case 401:
      return SIGN_IN_MESSAGES.wrongCredentials;
    case 403:
      return SIGN_IN_MESSAGES.blocked;
    case 429:
      return tooManyAttemptsMessageFor(error);
    default:
      return SIGN_IN_MESSAGES.unavailable;
  }
}

/** The sign-in screen (REQ-AU-030, REQ-AU-031, REQ-AU-036). */
@Component({
  selector: 'app-sign-in',
  imports: [
    ReactiveFormsModule,
    MatButtonModule,
    MatCardModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    MatProgressBarModule,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './sign-in.html',
  styleUrl: './sign-in.scss',
})
export class SignIn {
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);
  private readonly formDirective = viewChild.required(FormGroupDirective);

  readonly form = inject(NonNullableFormBuilder).group({
    signInName: ['', [Validators.required, Validators.maxLength(254)]],
    password: ['', [Validators.required, Validators.maxLength(1024)]],
  });
  readonly busy = signal(false);
  readonly message = signal('');
  readonly passwordVisible = signal(false);

  togglePasswordVisible(): void {
    this.passwordVisible.update((visible) => !visible);
  }

  async submit(): Promise<void> {
    if (this.busy()) {
      return;
    }
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    const { signInName, password } = this.form.getRawValue();
    this.busy.set(true);
    this.message.set('');
    try {
      await this.auth.signIn(signInName, password);
    } catch (error) {
      this.message.set(refusalMessage(error));
      // Also clears the submitted state, so the emptied password shows no "required" error.
      this.formDirective().resetForm({ signInName, password: '' });
      return;
    } finally {
      this.busy.set(false);
    }
    const returnUrl = this.route.snapshot.queryParamMap.get('returnUrl');
    await this.router.navigateByUrl(safeReturnUrl(returnUrl, this.router));
  }
}
