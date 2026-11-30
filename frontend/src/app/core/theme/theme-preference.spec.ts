import { parsePreference, resolveTheme } from './theme-preference';

describe('parsePreference', () => {
  it.each(['light', 'dark', 'system'] as const)('REQ-FE-006: accepts stored value "%s"', (v) => {
    expect(parsePreference(v)).toBe(v);
  });

  it.each([null, undefined, '', 'DARK', 'blue', 42, {}])(
    'REQ-FE-007: treats invalid value %j as "system"',
    (v) => {
      expect(parsePreference(v)).toBe('system');
    },
  );
});

describe('resolveTheme', () => {
  it('REQ-FE-001: system + OS dark -> dark', () => {
    expect(resolveTheme('system', true)).toBe('dark');
  });

  it('REQ-FE-001/REQ-FE-008: system + OS light or no preference -> light', () => {
    expect(resolveTheme('system', false)).toBe('light');
  });

  it('REQ-FE-004: explicit preference wins over the OS', () => {
    expect(resolveTheme('light', true)).toBe('light');
    expect(resolveTheme('dark', false)).toBe('dark');
  });
});
