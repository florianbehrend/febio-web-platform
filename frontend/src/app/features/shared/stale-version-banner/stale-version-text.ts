import { NOT_SAVED_MESSAGE, StaleVersion } from '../../../core/api/problem';
import { changeTimeInSentence } from '../last-changed/change-time';

/** Why a change was refused for its version (REQ-GR-075, spec 011 contracts/ui-screens.md). */
export function staleVersionText(
  item: 'setup' | 'material',
  stale: StaleVersion,
  locale: string,
): string {
  return `${whatChanged(item, stale, locale)} ${NOT_SAVED_MESSAGE}`;
}

function whatChanged(item: string, stale: StaleVersion, locale: string): string {
  if (stale.last_changed_by_me && stale.last_change_source === 'processing') {
    return 'The geometry you uploaded has been imported.';
  }
  const when = changeTimeInSentence(stale.last_changed_at, locale);
  if (stale.last_changed_by_me) {
    return `You changed this ${item} in another tab or window ${when}.`;
  }
  return stale.last_changed_by === null
    ? `This ${item} was changed ${when}.`
    : `${stale.last_changed_by} changed this ${item} ${when}.`;
}
