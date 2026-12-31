import { FormErrors, isConflict, toFormErrors } from '../../core/api/problem';

/** REQ-GR-002: 1 to 80 characters. */
export const MAX_GROUP_NAME_LENGTH = 80;

/** The messages for the name field: also "already exists" is about the name (REQ-GR-003). */
export function nameErrors(error: unknown): FormErrors {
  const errors = toFormErrors(error);
  return isConflict(error) && errors.formError
    ? { fieldErrors: { name: errors.formError }, formError: null }
    : errors;
}
