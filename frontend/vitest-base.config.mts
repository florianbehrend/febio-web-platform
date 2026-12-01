import { defineConfig } from 'vitest/config';

// Coverage gate (REQ-FE-017, Constitution Principle II): fail below 70 %.
export default defineConfig({
  test: {
    coverage: {
      provider: 'v8',
      exclude: ['src/main.ts', '**/*.spec.ts'],
      thresholds: { statements: 70, branches: 70, functions: 70, lines: 70 },
    },
  },
});
