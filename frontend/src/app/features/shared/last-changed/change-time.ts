import { formatDate } from '@angular/common';

function isToday(date: Date): boolean {
  return date.toDateString() === new Date().toDateString();
}

/** "14:02", or "3 Dec 2026, 14:02" when it was not today (spec 011 contracts/ui-screens.md). */
export function changeTime(iso: string, locale: string): string {
  const date = new Date(iso);
  return formatDate(date, isToday(date) ? 'HH:mm' : 'd MMM y, HH:mm', locale);
}

/** The same time within a sentence: "at 14:02", or "on 3 Dec 2026 at 14:02". */
export function changeTimeInSentence(iso: string, locale: string): string {
  const date = new Date(iso);
  const time = `at ${formatDate(date, 'HH:mm', locale)}`;
  return isToday(date) ? time : `on ${formatDate(date, 'd MMM y', locale)} ${time}`;
}
