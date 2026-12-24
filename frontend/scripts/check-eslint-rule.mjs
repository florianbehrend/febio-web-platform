// REQ-SI-091: proves that ESLint rejects direct backend access outside src/app/core/api.
import { readFile } from 'node:fs/promises';
import { ESLint } from 'eslint';

const code = await readFile('eslint-fixtures/bad-api-access.ts', 'utf8');
const eslint = new ESLint();

async function rules(filePath) {
  const [result] = await eslint.lintText(code, { filePath });
  return result.messages.map((message) => message.ruleId);
}

const outside = await rules('src/app/features/example/bad-api-access.ts');
const imports = outside.filter((rule) => rule === 'no-restricted-imports').length;
const paths = outside.filter((rule) => rule === 'no-restricted-syntax').length;
if (imports !== 1 || paths !== 2) {
  console.error(
    `REQ-SI-091 FAILED: expected 1 import and 2 path findings outside the API layer, got ${imports} and ${paths}.`,
  );
  process.exit(1);
}
const inside = await rules('src/app/core/api/bad-api-access.ts');
if (inside.includes('no-restricted-imports') || inside.includes('no-restricted-syntax')) {
  console.error('REQ-SI-091 FAILED: the API layer itself must be allowed to use HttpClient.');
  process.exit(1);
}
console.log('REQ-SI-091 OK: ESLint rejects HttpClient and API paths outside src/app/core/api.');

// REQ-FE-020: proves that ESLint rejects controls that the browser draws outside the theme, in
// template files and in inline templates.
async function nativeControlLines(fixture, inline = false) {
  const template = await readFile(`eslint-fixtures/${fixture}`, 'utf8');
  const source = inline
    ? `import { Component } from '@angular/core';\n@Component({ selector: 'app-example', template: \`${template}\` })\nexport class Example {}\n`
    : template;
  const [result] = await eslint.lintText(source, {
    filePath: `src/app/features/example/example.${inline ? 'ts' : 'html'}`,
  });
  const broken = result.messages.find((message) => message.fatal);
  if (broken) {
    console.error(`REQ-FE-020 FAILED: ${fixture} could not be parsed: ${broken.message}`);
    process.exit(1);
  }
  return result.messages
    .filter((message) => message.ruleId === 'no-restricted-syntax')
    .map((message) => message.line - (inline ? 1 : 0));
}

const badControls = await readFile('eslint-fixtures/bad-native-controls.html', 'utf8');
const expected = badControls
  .split('\n')
  .flatMap((line, index) => (/^<(?!!--)/.test(line) ? [index + 1] : []));
for (const inline of [false, true]) {
  const where = inline ? 'an inline template' : 'a template file';
  const found = await nativeControlLines('bad-native-controls.html', inline);
  if (expected.length === 0 || found.join() !== expected.join()) {
    console.error(
      `REQ-FE-020 FAILED: expected findings on lines ${expected.join()} in ${where}, got ${found.join() || 'none'}.`,
    );
    process.exit(1);
  }
  const wrong = await nativeControlLines('good-controls.html', inline);
  if (wrong.length > 0) {
    console.error(`REQ-FE-020 FAILED: allowed controls reported in ${where}: ${wrong.join()}.`);
    process.exit(1);
  }
}
console.log('REQ-FE-020 OK: ESLint rejects controls that the browser draws outside the theme.');
