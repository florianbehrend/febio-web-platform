import AxeBuilder from '@axe-core/playwright';
import { Page, expect, test } from '@playwright/test';
import { presetPreference, stubSignedIn } from './helpers';
import { SETUP_ID, stubSetupApi } from './setup-api-stub';

const WITH_GEOMETRY = { exists: true, name: 'O-ring seal', hasGeometry: true, filename: 'a.step' };
const LOADS = `/setups/${SETUP_ID}/loads`;
const INTERACTIONS = `/setups/${SETUP_ID}/interactions`;

function partCard(page: Page, index: number) {
  return page.locator('app-loads-step [data-part]').nth(index);
}

function group(page: Page, name: string) {
  return page.getByRole('group', { name, exact: true });
}

function contactRow(page: Page, index: number) {
  return page.locator('app-interactions-step [data-contact]').nth(index);
}

/** WCAG 2.1 A and AA violations of the page, as in the scans of the other screens. */
async function violations(page: Page) {
  const results = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .analyze();
  return results.violations.map((v) => ({
    rule: v.id,
    nodes: v.nodes.map((n) => n.target.join(' ')),
  }));
}

/** The reference case: the seating is fixed, the housing moves 4 mm in −y. */
async function enterReferenceLoads(page: Page) {
  await group(page, 'Fixed directions of Assembly.2').getByLabel('y').check();
  await expect(partCard(page, 1)).toContainText('Fixed in y');
  const movement = group(page, 'Movement of Assembly');
  await movement.getByLabel('Axis').selectOption('-y');
  await movement.getByLabel('Distance').fill('4.0');
  await movement.getByLabel('Distance').press('Enter');
  await expect(partCard(page, 0)).toContainText('4 mm in −y');
}

async function addContact(page: Page, first: string, second: string, friction: string) {
  await page.getByRole('button', { name: 'Add contact' }).click();
  await page.getByLabel('First part').selectOption({ label: first });
  await page.getByLabel('Second part').selectOption({ label: second });
  await page.getByLabel('Coefficient of friction').fill(friction);
  await page.getByRole('button', { name: 'Add', exact: true }).click();
  await expect(page.locator('app-interactions-step form')).toHaveCount(0);
}

test.describe('US3 and US4: loads and contacts', () => {
  test.beforeEach(async ({ page }) => {
    await stubSignedIn(page);
  });

  test('REQ-SI-050, REQ-SI-051, REQ-SI-056, REQ-SI-057: fix a part, move another, see both after a reload', async ({
    page,
  }) => {
    await stubSetupApi(page, WITH_GEOMETRY);
    await page.goto(LOADS);
    await expect(page.locator('app-loads-step [data-part]')).toHaveCount(3);
    await expect(page.locator('[data-held-stiff]')).toHaveCount(0);

    await enterReferenceLoads(page);

    // REQ-SI-057: "held stiff" at the part and in the part list, with its explanation.
    const chip = partCard(page, 1).locator('[data-held-stiff]');
    await expect(chip).toHaveText('held stiff');
    await chip.hover();
    await expect(page.locator('.mat-mdc-tooltip')).toContainText(
      'This part keeps its shape during the simulation',
    );
    await expect(chip).toHaveAccessibleDescription(/keeps its shape during the simulation/);
    const listed = page.getByRole('listbox', { name: 'Parts' }).getByRole('option');
    await expect(listed.nth(0)).toContainText('held stiff');
    await expect(listed.nth(0)).toHaveAccessibleDescription(
      /keeps its shape during the simulation/,
    );
    await expect(listed.nth(2)).toHaveAccessibleDescription('');
    await expect(listed.nth(1)).toContainText('held stiff');
    await expect(listed.nth(2)).not.toContainText('held stiff');

    await page.reload();
    await expect(partCard(page, 1)).toContainText('Fixed in y');
    await expect(group(page, 'Fixed directions of Assembly.2').getByLabel('y')).toBeChecked();
    await expect(group(page, 'Movement of Assembly').getByLabel('Axis')).toHaveValue('-y');
    await expect(group(page, 'Movement of Assembly').getByLabel('Distance')).toHaveValue('4');
  });

  test('REQ-SI-052, REQ-SI-053, REQ-SI-058: a force in components; zero and text are flagged', async ({
    page,
  }) => {
    await stubSetupApi(page, WITH_GEOMETRY);
    await page.goto(LOADS);
    const force = group(page, 'Force of Assembly.3');
    await force.getByLabel('Size').fill('strong');
    await force.getByLabel('Size').press('Tab');
    await expect(partCard(page, 2).getByRole('alert').last()).toContainText('Enter a number');

    await force.getByRole('radio', { name: 'Components' }).click();
    for (const axis of ['x', 'y', 'z']) {
      await force.getByLabel(axis, { exact: true }).fill('0');
    }
    await force.getByLabel('z', { exact: true }).press('Enter');
    await expect(partCard(page, 2).getByRole('alert').last()).toContainText('zero');
    await expect(partCard(page, 2)).toContainText('No force');

    await force.getByLabel('x', { exact: true }).fill('10');
    await force.getByLabel('z', { exact: true }).fill('-2.5');
    await force.getByLabel('z', { exact: true }).press('Enter');
    await expect(partCard(page, 2)).toContainText('(10, 0, −2.5) N');
    // A force alone does not hold the part stiff.
    await expect(partCard(page, 2).locator('[data-held-stiff]')).toHaveCount(0);

    await force.getByRole('button', { name: 'Remove force' }).click();
    await expect(partCard(page, 2)).toContainText('No force');
  });

  test('REQ-SI-054: a direction cannot be fixed and moved; the reason is shown at the part', async ({
    page,
  }) => {
    await stubSetupApi(page, WITH_GEOMETRY);
    await page.goto(LOADS);
    await enterReferenceLoads(page);

    // The seating is fixed in y: a movement in y is refused, one in x is accepted.
    const movement = group(page, 'Movement of Assembly.2');
    await movement.getByLabel('Axis').selectOption('+y');
    await movement.getByLabel('Distance').fill('1');
    await movement.getByLabel('Distance').press('Enter');
    await expect(partCard(page, 1)).toContainText(
      'The part is fixed in y. It cannot have a prescribed movement in that direction.',
    );
    await expect(partCard(page, 1)).toContainText('No movement');
    await movement.getByLabel('Axis').selectOption('+x');
    await movement.getByLabel('Distance').press('Enter');
    await expect(partCard(page, 1)).toContainText('1 mm in +x');
    await expect(partCard(page, 1)).not.toContainText('cannot have');

    // The housing moves in y: fixing it in y is refused and the checkbox stays empty.
    const fixed = group(page, 'Fixed directions of Assembly');
    await fixed.getByLabel('y').click();
    await expect(partCard(page, 0)).toContainText(
      'The part has a prescribed movement in y. It cannot be fixed in that direction.',
    );
    await expect(fixed.getByLabel('y')).not.toBeChecked();
    await fixed.getByLabel('x').check();
    await expect(partCard(page, 0)).toContainText('Fixed in x');
  });

  test('REQ-SI-060 to REQ-SI-064: add contacts, change the friction, delete one', async ({
    page,
  }) => {
    await stubSetupApi(page, WITH_GEOMETRY);
    await page.goto(INTERACTIONS);
    await expect(page.getByText('No contacts yet')).toBeVisible();

    await addContact(page, 'Assembly.3', 'Assembly', '0.05');
    await expect(contactRow(page, 0)).toContainText('Assembly – Assembly.3');
    await expect(page.getByLabel('Friction between Assembly and Assembly.3')).toHaveValue('0.05');

    // REQ-SI-061: the pair that exists is not offered again; a negative value is flagged.
    await page.getByRole('button', { name: 'Add contact' }).click();
    await page.getByLabel('First part').selectOption({ label: 'Assembly.3' });
    await expect(page.getByLabel('Second part').locator('option')).toHaveText([
      'Choose a part…',
      'Assembly.2',
    ]);
    await page.getByLabel('Second part').selectOption({ label: 'Assembly.2' });
    await page.getByLabel('Coefficient of friction').fill('-0.1');
    await page.getByRole('button', { name: 'Add', exact: true }).click();
    await expect(page.locator('app-interactions-step form')).toContainText(
      'Enter a number of 0 or more.',
    );
    // REQ-SI-062: above 1 is saved, with a warning.
    await page.getByLabel('Coefficient of friction').fill('1.5');
    await expect(page.locator('app-interactions-step form')).toContainText('unusually high');
    await page.getByRole('button', { name: 'Add', exact: true }).click();
    await expect(contactRow(page, 1)).toContainText('Assembly.2 – Assembly.3');
    await expect(contactRow(page, 1)).toContainText('unusually high');

    // REQ-SI-063: Enter saves a new friction; the warning goes with the value.
    const friction = page.getByLabel('Friction between Assembly.2 and Assembly.3');
    await friction.fill('0.01');
    await friction.press('Enter');
    await expect(contactRow(page, 1)).not.toContainText('unusually high');
    await page.reload();
    await expect(page.getByLabel('Friction between Assembly.2 and Assembly.3')).toHaveValue('0.01');

    await page
      .getByRole('button', { name: 'Delete contact between Assembly and Assembly.3' })
      .click();
    await expect(page.locator('app-interactions-step [data-contact]')).toHaveCount(1);
    await expect(contactRow(page, 0)).toContainText('Assembly.2 – Assembly.3');
  });

  for (const theme of ['light', 'dark'] as const) {
    test(`REQ-SI-095: no accessibility violations on the Loads and Interactions steps (${theme})`, async ({
      page,
    }) => {
      await presetPreference(page, theme);
      await stubSetupApi(page, WITH_GEOMETRY);
      await page.goto(LOADS);
      await enterReferenceLoads(page);
      await group(page, 'Force of Assembly.3').getByRole('radio', { name: 'Components' }).click();
      const blocked = group(page, 'Movement of Assembly.2');
      await blocked.getByLabel('Axis').selectOption('+y');
      await blocked.getByLabel('Distance').fill('1');
      await blocked.getByLabel('Distance').press('Enter');
      await expect(partCard(page, 1)).toContainText('cannot have');
      expect(await violations(page)).toEqual([]);

      await page.goto(INTERACTIONS);
      expect(await violations(page)).toEqual([]);
      await addContact(page, 'Assembly', 'Assembly.3', '1.5');
      await page.getByRole('button', { name: 'Add contact' }).click();
      await page.getByRole('button', { name: 'Add', exact: true }).click();
      await expect(page.locator('app-interactions-step form')).toContainText('Choose two parts.');
      expect(await violations(page)).toEqual([]);
    });
  }
});
