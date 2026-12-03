import AxeBuilder from '@axe-core/playwright';
import { Page, expect, test } from '@playwright/test';
import { presetPreference, stubSignedIn } from './helpers';
import { SETUP_ID, stubSetupApi } from './setup-api-stub';

const WITH_GEOMETRY = { exists: true, name: 'O-ring seal', hasGeometry: true, filename: 'a.step' };

function row(page: Page, name: string) {
  return page.getByRole('row').filter({ has: page.getByRole('rowheader', { name }) });
}

function partCard(page: Page, index: number) {
  return page.locator('app-materials-step [data-part]').nth(index);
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

/** Quickstart Scenario 5, step 2: a Neo-Hooke material from a hardness of 70 Shore A. */
async function createNbr(page: Page) {
  await page.getByRole('button', { name: 'New material' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel('Name').fill('NBR 70');
  await dialog.getByLabel('Model').selectOption('neo_hooke');
  await dialog.getByLabel('Density').fill('1250');
  await dialog.getByLabel('From Shore A hardness').check();
  await dialog.getByLabel('Hardness', { exact: true }).fill('70');
  // REQ-SI-041: the estimate fills the coefficients, and they stay editable.
  await expect(dialog.getByLabel('C10')).toHaveValue('0.92');
  await expect(dialog.getByLabel('Bulk modulus')).toHaveValue('183');
  await expect(dialog.getByLabel('C10')).toBeEditable();
  await dialog.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
}

test.describe('US2: material library and assignment (quickstart Scenario 5)', () => {
  test.beforeEach(async ({ page }) => {
    await stubSignedIn(page);
  });

  test('REQ-SI-030, REQ-SI-037: predefined materials are listed and cannot be edited', async ({
    page,
  }) => {
    await stubSetupApi(page);
    await page.goto('/materials');
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Materials');
    await expect(page.getByRole('rowheader')).toHaveText([/Rubber 50 Shore A/, /Steel/]);

    const steel = row(page, 'Steel');
    await expect(steel).toContainText('predefined');
    await expect(steel).toContainText('Linear elastic');
    await expect(steel).toContainText('7850 kg/m³');
    await expect(steel).toContainText('210000 MPa');
    await expect(steel.getByRole('button')).toHaveCount(1);
    await expect(steel.getByRole('button', { name: 'Copy Steel' })).toBeVisible();
    await expect(row(page, 'Rubber 50 Shore A')).toContainText(
      'estimated from hardness (50 Shore A)',
    );
    await expect(page.getByText('No materials of your own yet')).toBeVisible();

    // REQ-SI-036: a copy is the way to change a predefined material.
    await steel.getByRole('button', { name: 'Copy Steel' }).click();
    const copy = row(page, 'Steel copy');
    await expect(copy.getByRole('button')).toHaveCount(3);
    await expect(copy).not.toContainText('predefined');
  });

  test('REQ-SI-041 to REQ-SI-043: a material from a hardness of 70 Shore A', async ({ page }) => {
    await stubSetupApi(page);
    await page.goto('/materials');
    await page.getByRole('button', { name: 'New material' }).click();
    const dialog = page.getByRole('dialog');
    await dialog.getByLabel('Model').selectOption('neo_hooke');
    await dialog.getByLabel('From Shore A hardness').check();

    // REQ-SI-042: outside 30 to 90 nothing is estimated and the range is stated.
    await dialog.getByLabel('Hardness', { exact: true }).fill('20');
    await expect(dialog.getByText('Enter a Shore A hardness from 30 to 90.')).toBeVisible();
    await expect(dialog.getByLabel('C10')).toHaveValue('');
    await dialog.getByRole('button', { name: 'Cancel' }).click();

    await createNbr(page);
    const nbr = row(page, 'NBR 70');
    await expect(nbr).toContainText('estimated from hardness (70 Shore A)');
    await expect(nbr).toContainText('C10 0.92 MPa');
    await expect(nbr).toContainText('Neo-Hooke');
  });

  test('REQ-SI-034, REQ-SI-035: the dialog names what is wrong', async ({ page }) => {
    await stubSetupApi(page);
    await page.goto('/materials');
    await page.getByRole('button', { name: 'New material' }).click();
    const dialog = page.getByRole('dialog');
    await dialog.getByRole('button', { name: 'Save' }).click();
    await expect(dialog.getByText('Enter a name.')).toBeVisible();
    await expect(dialog.getByText('Enter a number above 0.')).toHaveCount(2);

    await dialog.getByLabel('Name').fill('steel'); // taken, in another letter case
    await dialog.getByLabel('Density').fill('7850');
    await dialog.getByLabel('Young’s modulus').fill('200000');
    await dialog.getByLabel('Poisson’s ratio').fill('0.3');
    await dialog.getByRole('button', { name: 'Save' }).click();
    await expect(dialog.getByRole('alert')).toContainText('already has this name');
    await expect(dialog.getByLabel('Young’s modulus')).toHaveValue('200000');
  });

  test('REQ-SI-038, REQ-SI-039, REQ-SI-045, REQ-SI-049: assign, edit in the library, update the part', async ({
    page,
  }) => {
    await stubSetupApi(page, WITH_GEOMETRY);
    await page.goto('/materials');
    await createNbr(page);

    // Assign it to the third part; the first gets steel, the second stays without.
    await page.goto(`/setups/${SETUP_ID}/materials`);
    await expect(partCard(page, 0)).toContainText('No material assigned'); // REQ-SI-047
    await page.getByLabel('Material for Assembly.3').selectOption({ label: 'NBR 70' });
    await page
      .getByLabel('Material for Assembly', { exact: true })
      .selectOption({ label: 'Steel' });
    const seal = partCard(page, 2);
    await expect(seal).toContainText('NBR 70');
    await expect(seal).toContainText('C10 0.92 MPa');
    await expect(seal).toContainText('Density 1250 kg/m³');
    await expect(seal).toContainText('estimated from hardness (70 Shore A)');
    await expect(partCard(page, 0)).toContainText('Young’s modulus 210000 MPa');
    await expect(partCard(page, 1)).toContainText('No material assigned');

    // Edit C10 in the library.
    await page.getByRole('link', { name: 'Open the material library' }).click();
    await expect(page).toHaveURL('/materials');
    await page.getByRole('button', { name: 'Edit NBR 70' }).click();
    const dialog = page.getByRole('dialog');
    await dialog.getByLabel('C10').fill('1.1');
    await dialog.getByRole('button', { name: 'Save' }).click();
    await expect(row(page, 'NBR 70')).toContainText('C10 1.1 MPa');

    // The part keeps the old value and says that the library has moved on.
    await page.goto(`/setups/${SETUP_ID}/materials`);
    await expect(seal).toContainText('C10 0.92 MPa');
    await expect(seal).toContainText('The library version has changed');
    await expect(partCard(page, 0)).not.toContainText('library version');

    await seal.getByRole('button', { name: 'Update to library version' }).click();
    await expect(seal).toContainText('C10 1.1 MPa');
    await expect(seal).not.toContainText('The library version has changed');

    // REQ-SI-046: remove the material again.
    await partCard(page, 0).getByRole('button', { name: 'Remove material' }).click();
    await expect(partCard(page, 0)).toContainText('No material assigned');
  });

  test('REQ-SI-039: a material deleted from the library stays with the part', async ({ page }) => {
    await stubSetupApi(page, WITH_GEOMETRY);
    await page.goto('/materials');
    await createNbr(page);
    await page.goto(`/setups/${SETUP_ID}/materials`);
    await page.getByLabel('Material for Assembly.2').selectOption({ label: 'NBR 70' });
    await expect(partCard(page, 1)).toContainText('NBR 70');

    await page.goto('/materials');
    await page.getByRole('button', { name: 'Delete NBR 70' }).click();
    await page.getByRole('dialog').getByRole('button', { name: 'Delete' }).click();
    await expect(page.getByRole('rowheader')).toHaveCount(2);

    await page.goto(`/setups/${SETUP_ID}/materials`);
    await expect(partCard(page, 1)).toContainText('deleted from the library');
    await expect(partCard(page, 1)).toContainText('C10 0.92 MPa');
  });

  for (const theme of ['light', 'dark'] as const) {
    test(`REQ-SI-095: no accessibility violations on the material screens (${theme})`, async ({
      page,
    }) => {
      await presetPreference(page, theme);
      await stubSetupApi(page, WITH_GEOMETRY);
      await page.goto('/materials');
      await createNbr(page);
      expect(await violations(page)).toEqual([]);

      await page.getByRole('button', { name: 'Edit NBR 70' }).click();
      await expect(page.getByRole('dialog')).toBeVisible();
      // The dialog fades in; half-transparent text would be measured as low contrast.
      await page.evaluate(() => Promise.all(document.getAnimations().map((a) => a.finished)));
      expect(await violations(page)).toEqual([]);
      await page.getByRole('button', { name: 'Cancel' }).click();

      await page.goto(`/setups/${SETUP_ID}/materials`);
      await page.getByLabel('Material for Assembly.3').selectOption({ label: 'NBR 70' });
      await expect(partCard(page, 2)).toContainText('NBR 70');
      expect(await violations(page)).toEqual([]);
    });
  }
});
