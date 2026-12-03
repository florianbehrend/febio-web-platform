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
