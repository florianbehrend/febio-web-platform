import { Locator, Page, expect, test } from '@playwright/test';
import { chooseOption, stubSignedIn } from './helpers';
import { SETUP_ID, SetupApiStub, stubSetupApi } from './setup-api-stub';

/**
 * The O-ring reference case of spec 003 through the screens (quickstart Scenarios 1 and 2):
 * three parts, steel and rubber 50 Shore A, the seating fixed, the housing moved 4.0 mm in
 * −y, two contacts with friction 0.05, mesh sizes 1.0 / 0.4 / 0.1 mm; then the second
 * friction variant by duplication.
 */
const STEP_FILE = {
  name: 'assembly.step',
  mimeType: 'application/octet-stream',
  buffer: Buffer.from('ISO-10303-21;'),
};
const NAMES = { Assembly: 'Housing', 'Assembly.2': 'Seating', 'Assembly.3': 'O-Ring' };
const MESH = { Housing: '0.4', Seating: '1.0', 'O-Ring': '0.1' };
const WITH_PARTS = {
  exists: true,
  name: 'O-ring reference',
  hasGeometry: true,
  filename: 'a.step',
};

function chip(page: Page) {
  return page.locator('a.chip');
}

function step(page: Page, name: string) {
  return page.getByRole('navigation', { name: 'Steps' }).getByRole('link', { name });
}

function findings(page: Page, severity: 'blocking' | 'warning') {
  return page.locator(`app-readiness-step [data-findings="${severity}"] a`);
}

function frictions(page: Page) {
  return page.locator('app-interactions-step [data-contact] input');
}

async function nameParts(page: Page) {
  for (const [from, to] of Object.entries(NAMES)) {
    const field = page.getByLabel(`Name of part ${from}`, { exact: true });
    await field.fill(to);
    await field.press('Enter');
    await expect(page.getByLabel(`Name of part ${to}`, { exact: true })).toHaveValue(to);
  }
}

async function assignMaterials(page: Page) {
  await step(page, 'Materials').click();
  for (const [part, material] of [
    ['Housing', 'Steel'],
    ['Seating', 'Steel'],
    ['O-Ring', 'Rubber 50 Shore A'],
  ]) {
    await chooseOption(page.getByLabel(`Material for ${part}`, { exact: true }), material);
    await expect(page.locator('app-materials-step [data-part]', { hasText: part })).toContainText(
      material,
    );
  }
}

async function enterLoads(page: Page) {
  await step(page, 'Loads').click();
  const fixed = page.getByRole('group', { name: 'Fixed directions of Seating', exact: true });
  for (const direction of ['x', 'y', 'z']) {
    await fixed.getByLabel(direction).check();
    await expect(fixed.getByLabel(direction)).toBeChecked();
    await expect(fixed.getByLabel(direction)).toBeEnabled(); // the save has ended
  }
  const movement = page.getByRole('group', { name: 'Movement of Housing', exact: true });
  await chooseOption(movement.getByLabel('Axis'), '−y');
  await movement.getByLabel('Distance').fill('4.0');
  await movement.getByLabel('Distance').press('Enter');
  await expect(movement).toContainText('4 mm in −y');
}

async function addContacts(page: Page, friction: string) {
  await step(page, 'Interactions').click();
  for (const other of ['Housing', 'Seating']) {
    await page.getByRole('button', { name: 'Add contact' }).click();
    await chooseOption(page.getByLabel('First part'), 'O-Ring');
    await chooseOption(page.getByLabel('Second part'), other);
    await page.getByLabel('Coefficient of friction').fill(friction);
    await page.getByRole('button', { name: 'Add', exact: true }).click();
    await expect(page.locator('app-interactions-step form')).toHaveCount(0);
  }
  await expect(frictions(page)).toHaveCount(2);
}

async function setMeshSizes(page: Page) {
  await step(page, 'Mesh').click();
  for (const [part, size] of Object.entries(MESH)) {
    const field = page.getByLabel(`Maximum mesh size of ${part} in mm`);
    await field.fill(size);
    await field.press('Enter');
    await expect(field).toHaveValue(String(Number(size)));
  }
}

/** Everything of Scenario 1 after the upload, in the order of the steps. */
async function enterReferenceCase(page: Page) {
  await nameParts(page);
  await assignMaterials(page);
  await enterLoads(page);
  await addContacts(page, '0.05');
  await setMeshSizes(page);
}

function stored(api: SetupApiStub, setupId = SETUP_ID) {
  const setup = api.setups.get(setupId)!;
  const names = new Map(setup.parts.map((part) => [part.part_id, part.name]));
  return {
    parts: setup.parts.map((part) => ({
      name: part.name,
      material: part.assigned?.copy.name ?? null,
      fixation: part.fixation ?? null,
      movement: part.movement ?? null,
      mesh: part.max_mesh_size_mm,
    })),
    contacts: setup.contacts
      .map((c) => [names.get(c.part_a_id), names.get(c.part_b_id), c.friction_coefficient])
      .map(([a, b, friction]) => `${[a, b].sort().join(' – ')}: ${friction}`)
      .sort(),
  };
}

const REFERENCE = {
  parts: [
    {
      name: 'Housing',
      material: 'Steel',
      fixation: null,
      movement: { dx_mm: 0, dy_mm: -4, dz_mm: 0 },
      mesh: 0.4,
    },
    {
      name: 'Seating',
      material: 'Steel',
      fixation: { x: true, y: true, z: true },
      movement: null,
      mesh: 1,
    },
    { name: 'O-Ring', material: 'Rubber 50 Shore A', fixation: null, movement: null, mesh: 0.1 },
  ],
  contacts: ['Housing – O-Ring: 0.05', 'O-Ring – Seating: 0.05'],
};

test.describe('US5: the reference case, its readiness and a second variant', () => {
  test.beforeEach(async ({ page }) => {
    await stubSignedIn(page);
  });

  test('SC-001, REQ-SI-081, REQ-SI-086, REQ-SI-087: the reference case becomes ready step by step and survives a reload', async ({
    page,
  }) => {
    test.slow(); // the whole of Scenario 1, with the 3D preview
    const api = await stubSetupApi(page);
    await page.goto('/setups');
    await page.getByRole('button', { name: 'New setup' }).click();
    await page.getByLabel('Name').fill('O-ring reference');
    await page.getByRole('button', { name: 'Create' }).click();
    await expect(page).toHaveURL(`/setups/${SETUP_ID}/geometry`);
    await expect(chip(page)).toHaveCount(0); // nothing to report before there is a geometry

    await page.getByLabel('Geometry file').setInputFiles(STEP_FILE);
    await expect(page.locator('app-model-viewer')).toHaveAttribute('data-loaded', 'true', {
      timeout: 20_000,
    });
    // Three materials, a fixation and a movement are missing (quickstart Scenario 4).
    await expect(chip(page)).toContainText('5 to fix');
    await nameParts(page);

    // REQ-SI-086, REQ-SI-087: the report names what is missing and leads to its place.
    await chip(page).click();
    await expect(page).toHaveURL(`/setups/${SETUP_ID}/readiness`);
    await expect(page.locator('[data-verdict]')).toContainText('Not ready for simulation');
    await expect(findings(page, 'blocking')).toHaveCount(5);
    await expect(findings(page, 'blocking').first()).toContainText('Housing has no material.');
    await expect(findings(page, 'warning')).toHaveCount(4);
    await findings(page, 'blocking').filter({ hasText: 'O-Ring has no material.' }).click();
    await expect(page).toHaveURL(`/setups/${SETUP_ID}/materials`);
    await expect(
      page.getByRole('listbox', { name: 'Parts' }).getByRole('option', { selected: true }),
    ).toContainText('O-Ring');

    await assignMaterials(page);
    await expect(chip(page)).toContainText('2 to fix');
    await enterLoads(page);
    await expect(chip(page)).toContainText('Ready'); // only warnings are left
    await step(page, 'Readiness').click();
    await expect(page.locator('[data-verdict]')).toContainText('Ready for simulation');
    await expect(findings(page, 'warning')).toHaveText([/No contact is defined/, /O-Ring has no/]);
    await findings(page, 'warning').first().click();
    await expect(page).toHaveURL(`/setups/${SETUP_ID}/interactions`);

    await addContacts(page, '0.05');
    await setMeshSizes(page);
    await step(page, 'Readiness').click();
    await expect(page.locator('[data-verdict]')).toContainText('Ready for simulation');
    await expect(page.locator('app-readiness-step [data-findings]')).toHaveCount(0);
    expect(stored(api)).toEqual(REFERENCE);

    // REQ-SI-094, SC-006: nothing needs a "save"; a reload shows what was entered.
    await page.reload();
    await expect(page.locator('[data-verdict]')).toContainText('Ready for simulation');
    await expect(chip(page)).toContainText('Ready');
    await step(page, 'Mesh').click();
    await expect(page.getByLabel('Maximum mesh size of O-Ring in mm')).toHaveValue('0.1');
    await step(page, 'Interactions').click();
    await expect(frictions(page)).toHaveCount(2);
    await expect(frictions(page).first()).toHaveValue('0.05');
    await step(page, 'Loads').click();
    await expect(page.getByRole('group', { name: 'Movement of Housing' })).toContainText(
      '4 mm in −y',
    );

    // The list shows the state too.
    await page.goto('/setups');
    await expect(page.getByRole('row', { name: /O-ring reference/ })).toContainText('Ready');
  });

  test('SC-009, REQ-SI-006, REQ-SI-007: a second friction variant by duplication', async ({
    page,
  }) => {
    test.slow();
    const api = await stubSetupApi(page, WITH_PARTS);
    await page.goto(`/setups/${SETUP_ID}/geometry`);
    await enterReferenceCase(page);
    await expect(chip(page)).toContainText('Ready');

    await page.goto('/setups');
    await page.getByRole('button', { name: 'Duplicate O-ring reference' }).click();

    // The copy is opened; nothing has to be uploaded or entered again.
    await expect(page).not.toHaveURL(new RegExp(SETUP_ID));
    await expect(page).toHaveURL(/\/setups\/[^/]+\/geometry$/);
    const copyId = /\/setups\/([^/]+)\//.exec(page.url())![1];
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('O-ring reference copy');
    await expect(chip(page)).toContainText('Ready');
    expect(stored(api, copyId)).toEqual(REFERENCE);

    await step(page, 'Interactions').click();
    await expect(frictions(page)).toHaveCount(2);
    for (const index of [0, 1]) {
      await frictions(page).nth(index).fill('0.01');
      await frictions(page).nth(index).press('Enter');
      await expect
        .poll(() => api.setups.get(copyId)!.contacts.map((c) => c.friction_coefficient)[index])
        .toBe(0.01);
    }
    await step(page, 'Readiness').click();
    await expect(page.locator('[data-verdict]')).toContainText('Ready for simulation');
    expect(stored(api, copyId).contacts).toEqual([
      'Housing – O-Ring: 0.01',
      'O-Ring – Seating: 0.01',
    ]);

    // The original is untouched, and both are listed.
    expect(stored(api)).toEqual(REFERENCE);
    await page.goto(`/setups/${SETUP_ID}/interactions`);
    await expect(frictions(page)).toHaveCount(2);
    for (const index of [0, 1]) {
      await expect(frictions(page).nth(index)).toHaveValue('0.05');
    }
    await page.goto('/setups');
    await expect(page.getByRole('row').filter({ hasText: 'O-ring reference' })).toHaveCount(2);
  });

  test('REQ-SI-072: a mesh size outside the range allowed is refused at its field', async ({
    page,
  }) => {
    const api = await stubSetupApi(page, WITH_PARTS);
    await page.goto(`/setups/${SETUP_ID}/mesh`);
    const field = page.getByLabel('Maximum mesh size of Assembly.3 in mm');
    await expect(field).toHaveValue('0.4');
    await expect(page.locator('app-mesh-step [data-part]').nth(2)).toContainText('0.01 to 17.9 mm');

    await field.fill('18');
    await field.press('Enter');
    await expect(
      page.getByText('Enter at most 17.9 mm, the largest dimension of the part.'),
    ).toBeVisible();
    await field.fill('0.0099');
    await field.press('Tab');
    await expect(page.getByText('Enter a number of at least 0.01 mm.')).toBeVisible();
    expect(api.state.parts[2].max_mesh_size_mm).toBe(0.4);

    await field.fill('0,5');
    await field.press('Enter');
    await expect.poll(() => api.state.parts[2].max_mesh_size_mm).toBe(0.5);
    await expect(page.getByText('Enter a number of at least 0.01 mm.')).toHaveCount(0);
  });
});

/** Press Tab until the element has the focus: how a keyboard user gets there. */
async function tabTo(page: Page, target: Locator) {
  // Like a keyboard user: Shift+Tab while the focus is below the target, Tab otherwise.
  // Tab past the end of the page does not lead back to its top in every browser (Firefox
  // keeps the focus near the end, #65), and a removed element leaves the focus on the body.
  for (let presses = 0; presses < 150; presses += 1) {
    const where = await target.evaluate((element) => {
      const focused = document.activeElement;
      if (focused === element) {
        return 'here';
      }
      if (focused === null || focused === document.body) {
        return 'lost';
      }
      return element.compareDocumentPosition(focused) & Node.DOCUMENT_POSITION_FOLLOWING
        ? 'below'
        : 'above';
    });
    if (where === 'here') {
      return;
    }
    await page.keyboard.press(where === 'below' ? 'Shift+Tab' : 'Tab');
  }
  throw new Error('The element cannot be reached with Tab.');
}

test.describe(
  'REQ-SI-095: the inputs can be entered with the keyboard alone',
  { tag: '@cross-browser' },
  () => {
    test.beforeEach(async ({ page }) => {
      await stubSignedIn(page);
    });

    test('Materials, Loads, Interactions and Mesh without the mouse', async ({ page }) => {
      test.slow();
      const api = await stubSetupApi(page, WITH_PARTS);
      for (const [index, name] of Object.values(NAMES).entries()) {
        api.state.parts[index].name = name;
      }
      await page.goto(`/setups/${SETUP_ID}/geometry`);
      await expect(page.getByRole('listbox', { name: 'Parts' }).getByRole('option')).toHaveCount(3);
      const keys = page.keyboard;

      // Materials: a closed select takes the first letters of an entry.
      await tabTo(page, step(page, 'Materials'));
      // The library must have been read before letters can pick from it. Waiting for the
      // response, not by opening the list: an opened list leaves its first entry active, and
      // typing that entry's first letter would then not choose it.
      const library = page.waitForResponse(
        (response) =>
          response.url().endsWith('/api/v1/materials') && response.request().method() === 'GET',
      );
      await keys.press('Enter');
      await expect(page).toHaveURL(`/setups/${SETUP_ID}/materials`);
      await library;
      for (const [part, letters, material] of [
        ['Housing', 'St', 'Steel'],
        ['Seating', 'St', 'Steel'],
        ['O-Ring', 'Ru', 'Rubber 50 Shore A'],
      ]) {
        const select = page.getByLabel(`Material for ${part}`, { exact: true });
        // No save is running: the select can take the keys.
        await expect(select).toBeEnabled();
        await tabTo(page, select);
        // Tab at once: letters typed just before leaving still pick the entry.
        await keys.type(letters);
        await keys.press('Tab');
        await expect(select).toHaveText(material);
        await expect
          .poll(() => stored(api).parts.find((p) => p.name === part)?.material)
          .toBe(material);
      }

      // Loads: checkboxes with Space; the movement as components, saved with Enter.
      await tabTo(page, step(page, 'Loads'));
      await keys.press('Enter');
      await expect(page).toHaveURL(`/setups/${SETUP_ID}/loads`);
      // Housing comes first on the page, so its movement is entered before the fixation.
      const movement = page.getByRole('group', { name: 'Movement of Housing', exact: true });
      // The two ways of entering a vector are one tab stop; the arrow keys move between them.
      await tabTo(page, movement.getByRole('radio', { name: 'Axis + distance' }));
      await keys.press('ArrowRight');
      await keys.press('Space');
      await expect(movement.getByRole('radio', { name: 'Components' })).toBeChecked();
      for (const [component, value] of [
        ['x', '0'],
        ['y', '-4.0'],
        ['z', '0'],
      ]) {
        await tabTo(page, movement.getByLabel(component, { exact: true }));
        await keys.type(value);
      }
      await keys.press('Enter');
      await expect
        .poll(() => api.state.parts[0].movement)
        .toEqual({ dx_mm: 0, dy_mm: -4, dz_mm: 0 });
      const fixed = page.getByRole('group', { name: 'Fixed directions of Seating', exact: true });
      for (const direction of ['x', 'y', 'z'] as const) {
        await tabTo(page, fixed.getByLabel(direction));
        await keys.press('Space');
        await expect.poll(() => api.state.parts[1].fixation?.[direction]).toBe(true);
        await expect(fixed.getByLabel(direction)).toBeEnabled();
      }

      // Interactions: the form with selects, a number and the Add button.
      await tabTo(page, step(page, 'Interactions'));
      await keys.press('Enter');
      await expect(page).toHaveURL(`/setups/${SETUP_ID}/interactions`);
      for (const [letter, count] of [
        ['H', 1],
        ['S', 2],
      ] as const) {
        await tabTo(page, page.getByRole('button', { name: 'Add contact' }));
        await keys.press('Enter');
        await tabTo(page, page.getByLabel('First part'));
        await keys.type('O');
        await tabTo(page, page.getByLabel('Second part'));
        await expect(page.getByLabel('First part')).toHaveText('O-Ring');
        await keys.type(letter);
        await tabTo(page, page.getByLabel('Coefficient of friction'));
        await keys.type('0.05');
        await keys.press('Enter');
        await expect.poll(() => api.state.contacts.length).toBe(count);
        await expect(page.locator('app-interactions-step form')).toHaveCount(0);
      }

      // Mesh: a number per part, saved with Enter or by leaving the field.
      await tabTo(page, step(page, 'Mesh'));
      await keys.press('Enter');
      await expect(page).toHaveURL(`/setups/${SETUP_ID}/mesh`);
      for (const [part, size] of Object.entries(MESH)) {
        const field = page.getByLabel(`Maximum mesh size of ${part} in mm`);
        await tabTo(page, field);
        await keys.press('ControlOrMeta+a');
        await keys.type(size);
        await keys.press('Enter');
        await expect
          .poll(() => stored(api).parts.find((p) => p.name === part)?.mesh)
          .toBe(Number(size));
      }

      expect(stored(api)).toEqual(REFERENCE);
      await tabTo(page, chip(page));
      await expect(chip(page)).toContainText('Ready');
      await keys.press('Enter');
      await expect(page.locator('[data-verdict]')).toContainText('Ready for simulation');
    });
  },
);
