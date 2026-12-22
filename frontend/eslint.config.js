// @ts-check
const eslint = require('@eslint/js');
const { defineConfig } = require('eslint/config');
const tseslint = require('typescript-eslint');
const angular = require('angular-eslint');
const prettier = require('eslint-config-prettier/flat');

module.exports = defineConfig([
  {
    ignores: [
      'dist/',
      'coverage/',
      '.angular/',
      'playwright-report/',
      'test-results/',
      // Generated from backend/openapi.json by `npm run api:generate` (ADR-009).
      'src/app/core/api/schema.d.ts',
    ],
  },
  {
    files: ['**/*.ts'],
    extends: [
      eslint.configs.recommended,
      tseslint.configs.recommended,
      tseslint.configs.stylistic,
      angular.configs.tsRecommended,
    ],
    processor: angular.processInlineTemplates,
    rules: {
      '@angular-eslint/directive-selector': [
        'error',
        {
          type: 'attribute',
          prefix: 'app',
          style: 'camelCase',
        },
      ],
      '@angular-eslint/component-selector': [
        'error',
        {
          type: 'element',
          prefix: 'app',
          style: 'kebab-case',
        },
      ],
    },
  },
  {
    // REQ-SI-091, ADR-009: only the API layer talks to the backend. Everything else uses
    // ApiClient, so paths and types stay in one place. Tests may name paths to check them.
    files: ['src/app/**/*.ts'],
    ignores: ['src/app/core/api/**', '**/*.spec.ts', 'src/app/**/testing/**'],
    rules: {
      'no-restricted-imports': [
        'error',
        {
          paths: [
            {
              name: '@angular/common/http',
              importNames: ['HttpClient'],
              message: 'Use ApiClient from src/app/core/api instead of HttpClient (ADR-009).',
            },
          ],
        },
      ],
      'no-restricted-syntax': [
        'error',
        {
          selector: 'Literal[value=/^\\/api\\//]',
          message: 'API paths belong in src/app/core/api (ADR-009).',
        },
        {
          selector: 'TemplateElement[value.raw=/^\\/api\\//]',
          message: 'API paths belong in src/app/core/api (ADR-009).',
        },
      ],
    },
  },
  {
    files: ['**/*.html'],
    extends: [angular.configs.templateRecommended, angular.configs.templateAccessibility],
    rules: {
      // REQ-FE-020, rule 1 of the design-tokens contract: no control of which the browser draws
      // a part outside the theme. Also applies to inline templates. A type bound with [type]
      // is not checked.
      'no-restricted-syntax': [
        'error',
        {
          selector: 'Element[name=/^(select|datalist|progress|meter)$/i]',
          message:
            'The browser draws this control outside the theme. Use the Angular Material component, e.g. mat-select (REQ-FE-020).',
        },
        {
          selector:
            'Element[name=/^input$/i] > TextAttribute[name=/^type$/i][value=/^(checkbox|radio|range|color|date|datetime-local|month|time|week)$/i]',
          message:
            'The browser draws this input outside the theme. Use the Angular Material component, e.g. mat-checkbox (REQ-FE-020).',
        },
      ],
    },
  },
  prettier,
]);
