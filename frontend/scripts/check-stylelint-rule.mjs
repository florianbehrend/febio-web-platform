// REQ-FE-013: proves that Stylelint rejects literal colours outside the theme files.
import stylelint from 'stylelint';

const result = await stylelint.lint({ files: 'stylelint-fixtures/bad-color.scss' });
const rules = result.results.flatMap((r) => r.warnings.map((w) => w.rule));

if (!rules.includes('color-no-hex')) {
  console.error('REQ-FE-013 FAILED: Stylelint did not report color-no-hex for a literal colour.');
  process.exit(1);
}
console.log('REQ-FE-013 OK: Stylelint rejects literal colours outside the theme files.');
