import { HttpErrorResponse } from '@angular/common/http';
import { FormErrors, NOT_SAVED_MESSAGE, StaleVersion } from './problem';

/** What a setup and a material state about their version (spec 011, REQ-GR-050). */
interface VersionedItem {
  version: number;
  last_changed_by: string | null;
  last_changed_at: string;
}

/** The item has a change that the user has not seen; found by reading it, not by a 412. */
export class StaleItemError extends Error {
  constructor(readonly stale: StaleVersion) {
    super(NOT_SAVED_MESSAGE);
  }

  toFormErrors(): FormErrors {
    return { fieldErrors: {}, formError: NOT_SAVED_MESSAGE, stale: this.stale };
  }
}

/**
 * True when a failed change may have been made all the same: its answer was lost or came from
 * a server that failed (REQ-GR-083). A 4xx answer proves that it was refused.
 */
export function outcomeUnknown(error: unknown): boolean {
  return !(error instanceof HttpErrorResponse && error.status >= 400 && error.status < 500);
}

/**
 * The version for the next change, after the outcome of one made on version `base` is unknown
 * and `item` was read again (REQ-GR-083). `raises` is by how much that change can have raised
 * the version. Any other change since then is not the user's own lost one, so it must not be
 * overwritten unseen (REQ-GR-053): throws `StaleItemError`.
 */
export function versionAfterLostAnswer(
  item: VersionedItem,
  base: number,
  userName: string | undefined,
  raises = 1,
): number {
  const mine = item.last_changed_by !== null && item.last_changed_by === userName;
  if (item.version === base || (mine && item.version <= base + raises)) {
    return item.version;
  }
  throw new StaleItemError({
    current_version: item.version,
    last_changed_by: item.last_changed_by,
    last_changed_at: item.last_changed_at,
    last_changed_by_me: mine,
    last_change_source: 'request',
    // At least one entry of the history per version (spec 014, REQ-CH-001).
    changes_since: item.version - base,
  });
}
