import { HttpErrorResponse } from '@angular/common/http';
import type { ApiSchemas } from './api-client';

/** Shown when a request fails for a reason the user cannot act on (contracts/ui-screens.md). */
export const SAVE_FAILED_MESSAGE = 'Could not save. Try again.';

/** At the field or action whose change was refused; the banner says why (REQ-GR-075). */
export const NOT_SAVED_MESSAGE = 'Your change was not saved.';

/** Who changed the item in the meantime, and when: a 412 answer (spec 011, REQ-GR-053). */
export type StaleVersion = Omit<
  ApiSchemas['PreconditionFailedProblem'],
  keyof ApiSchemas['Problem']
>;

/**
 * Largest geometry file the platform accepts (REQ-SI-013). The same value as the backend's
 * `MAX_UPLOAD_BYTES` default; the three limits (this one, `MAX_UPLOAD_BYTES` and the proxy's
 * `NGINX_MAX_BODY_SIZE`) change together (spec 003 contracts/configuration-and-logs.md).
 */
export const MAX_UPLOAD_BYTES = 50 * 1024 * 1024;
export const UPLOAD_TOO_LARGE_MESSAGE = `The file is larger than the limit of ${MAX_UPLOAD_BYTES / (1024 * 1024)} MB.`;

/** An API error, split into messages for single form fields and one for the whole form. */
export interface FormErrors {
  /** Message per field, keyed by the field path without `body.` (`name`, `parameters.c10_mpa`). */
  fieldErrors: Record<string, string>;
  formError: string | null;
  /** Set when the API refused the change because the user is not the owner (REQ-OW-034). */
  forbidden?: boolean;
  /** Set when the change was made on an old version of the item (REQ-GR-075). */
  stale?: StaleVersion;
}

interface FieldError {
  field: string;
  message: string;
}

function isFieldError(value: unknown): value is FieldError {
  const item = value as Partial<FieldError> | null;
  return typeof item?.field === 'string' && typeof item.message === 'string';
}

function staleVersion(error: HttpErrorResponse): StaleVersion | null {
  const body = error.error as Partial<ApiSchemas['PreconditionFailedProblem']> | null;
  if (error.status !== 412 || typeof body?.last_changed_at !== 'string') {
    return null;
  }
  return {
    current_version: body.current_version ?? 0,
    last_changed_by: body.last_changed_by ?? null,
    last_changed_at: body.last_changed_at,
    last_changed_by_me: body.last_changed_by_me === true,
    last_change_source: body.last_change_source ?? 'request',
    changes_since: body.changes_since ?? 0,
  };
}

/** `body.name` → `name`; a message for the body as a whole has no field. */
function fieldPath(field: string): string {
  const [location, ...rest] = field.split('.');
  return ['body', 'query', 'path'].includes(location) ? rest.join('.') : field;
}

/**
 * Turns a failed API call into messages for a form (REQ-SI-092).
 *
 * 422: each `errors[].field` message goes to its field; messages without a field go to the
 * form. Other 4xx: the Problem `detail` is shown at the place of the action. A 413 without
 * a Problem body comes from the proxy in front of the API and gets the sentence stating the
 * limit (REQ-SI-013). 412: the item was changed in the meantime; `stale` says by whom
 * (REQ-GR-053). Network errors, 5xx and 428, which only a broken client gets: one general
 * sentence.
 */
export function toFormErrors(error: unknown): FormErrors {
  const failed: FormErrors = { fieldErrors: {}, formError: SAVE_FAILED_MESSAGE };
  if (!(error instanceof HttpErrorResponse) || error.status < 400 || error.status >= 500) {
    return failed;
  }
  if (error.status === 428) {
    return failed;
  }
  const stale = staleVersion(error);
  if (stale) {
    return { fieldErrors: {}, formError: NOT_SAVED_MESSAGE, stale };
  }
  const body = (error.error ?? {}) as { detail?: unknown; errors?: unknown };
  const detail = typeof body.detail === 'string' && body.detail ? body.detail : null;
  const errors = Array.isArray(body.errors) ? body.errors.filter(isFieldError) : [];
  if (error.status === 422 && errors.length > 0) {
    const fieldErrors: Record<string, string> = {};
    const unmatched: string[] = [];
    for (const { field, message } of errors) {
      const path = fieldPath(field);
      if (!path) {
        unmatched.push(message);
      } else if (!(path in fieldErrors)) {
        fieldErrors[path] = message;
      }
    }
    return { fieldErrors, formError: unmatched.length > 0 ? unmatched.join(' ') : null };
  }
  if (detail) {
    return { fieldErrors: {}, formError: detail };
  }
  return error.status === 413 ? { fieldErrors: {}, formError: UPLOAD_TOO_LARGE_MESSAGE } : failed;
}

/** True for a 404 answer: the thing the user opened does not exist (any more). */
export function isNotFound(error: unknown): boolean {
  return error instanceof HttpErrorResponse && error.status === 404;
}

/** True for a 403 answer: only the owner may change the item (spec 006, REQ-OW-034). */
export function isForbidden(error: unknown): boolean {
  return error instanceof HttpErrorResponse && error.status === 403;
}

/** True for a 409 answer: the change clashes with what is stored, for example a name in use. */
export function isConflict(error: unknown): boolean {
  return error instanceof HttpErrorResponse && error.status === 409;
}
