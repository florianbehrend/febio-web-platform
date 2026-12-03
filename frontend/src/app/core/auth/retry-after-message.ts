import { HttpErrorResponse } from '@angular/common/http';

/**
 * The 429 message from contracts/ui-screens.md (REQ-AU-036). The backend sends Retry-After
 * in whole seconds; anything else falls back to "Try again later."
 */
export function tooManyAttemptsMessage(retryAfter: string | null): string {
  const seconds = /^\d+$/.test(retryAfter ?? '') ? Number(retryAfter) : 0;
  if (seconds < 1) {
    return 'Too many failed attempts. Try again later.';
  }
  const minutes = Math.ceil(seconds / 60);
  return `Too many failed attempts. Try again in ${minutes} ${minutes === 1 ? 'minute' : 'minutes'}.`;
}

/** {@link tooManyAttemptsMessage} for a 429 response. */
export function tooManyAttemptsMessageFor(error: HttpErrorResponse): string {
  return tooManyAttemptsMessage(error.headers.get('Retry-After'));
}
