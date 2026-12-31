const UNITS: [Intl.RelativeTimeFormatUnit, number][] = [
  ['year', 365 * 24 * 3600],
  ['month', 30 * 24 * 3600],
  ['day', 24 * 3600],
  ['hour', 3600],
  ['minute', 60],
];

/** "2 hours ago"; "just now" within the last minute, also when the server's clock is ahead. */
export function relativeTime(iso: string, locale: string): string {
  const seconds = (Date.now() - new Date(iso).getTime()) / 1000;
  const found = UNITS.find(([, size]) => seconds >= size);
  if (!found) {
    return 'just now';
  }
  const [unit, size] = found;
  return new Intl.RelativeTimeFormat(locale).format(-Math.floor(seconds / size), unit);
}
