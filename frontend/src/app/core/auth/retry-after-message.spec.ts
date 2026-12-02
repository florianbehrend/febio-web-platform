import { tooManyAttemptsMessage } from './retry-after-message';

describe('tooManyAttemptsMessage', () => {
  for (const [retryAfter, minutes] of [
    ['900', '15 minutes'],
    ['61', '2 minutes'],
    ['120', '2 minutes'],
    ['59', '1 minute'],
    ['1', '1 minute'],
  ] as const) {
    it(`REQ-AU-036: Retry-After ${retryAfter} reads "Try again in ${minutes}."`, () => {
      expect(tooManyAttemptsMessage(retryAfter)).toBe(
        `Too many failed attempts. Try again in ${minutes}.`,
      );
    });
  }

  for (const retryAfter of [null, '', '0', '-5', 'abc', 'Wed, 02 Dec 2026 12:00:00 GMT']) {
    it(`REQ-AU-036: Retry-After ${JSON.stringify(retryAfter)} falls back to "Try again later."`, () => {
      expect(tooManyAttemptsMessage(retryAfter)).toBe('Too many failed attempts. Try again later.');
    });
  }
});
