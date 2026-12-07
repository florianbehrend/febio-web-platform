import AxeBuilder from '@axe-core/playwright';
import { Page, expect, test } from '@playwright/test';
import { presetPreference, shownTheme, stubSignedIn } from './helpers';
import { BODY_IDS, SETUP_ID, stubSetupApi } from './setup-api-stub';

const STEP_FILE = {
  name: 'assembly.step',
  mimeType: 'application/octet-stream',
  buffer: Buffer.from('ISO-10303-21;'),
};

function fileInput(page: Page) {
  return page.getByLabel('Geometry file');
}

function viewer(page: Page) {
  return page.locator('app-model-viewer');
}

function partRows(page: Page) {
  return page.getByRole('listbox', { name: 'Parts' }).getByRole('option');
}

async function uploadAndWait(page: Page) {
  await fileInput(page).setInputFiles(STEP_FILE);
  await expect(viewer(page)).toHaveAttribute('data-loaded', 'true', { timeout: 20_000 });
}

test.describe('US1: upload a geometry and name its parts', () => {
  test.beforeEach(async ({ page }) => {
    await stubSignedIn(page);
  });

  test('the start page is the setup list, with header links', async ({ page }) => {
    await stubSetupApi(page);
    await page.goto('/');
    await expect(page).toHaveURL('/setups');
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Setups');
    await expect(page.getByText('No setups yet')).toBeVisible();
    await expect(page.getByRole('navigation', { name: 'Main' }).getByRole('link')).toHaveText([
      'Setups',
      'Materials',
    ]);
  });

  test('REQ-SI-001, REQ-SI-014, REQ-SI-015: create a setup, upload a file, see three parts', async ({
    page,
  }) => {
    const api = await stubSetupApi(page);
    await page.goto('/setups');
    await page.getByRole('button', { name: 'New setup' }).click();
    await page.getByLabel('Name').fill('O-ring seal');
    await page.getByRole('button', { name: 'Create' }).click();
    await expect(page).toHaveURL(`/setups/${SETUP_ID}/geometry`);
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('O-ring seal');

    // REQ-SI-027, REQ-SI-093: steps 2 to 6 are not offered before there is a geometry.
    const steps = page.getByRole('navigation', { name: 'Steps' });
    // The others are announced as unavailable links (REQ-SI-095, review of pull request 57).
    await expect(steps.getByRole('link', { disabled: false })).toHaveText([/Geometry/]);
    await expect(steps.getByRole('link', { disabled: true })).toHaveText([
      'Materials',
      'Loads',
      'Interactions',
      'Mesh',
      'Readiness',
    ]);
    await expect(viewer(page)).toHaveAttribute('data-loaded', 'false');

    await fileInput(page).setInputFiles(STEP_FILE);
    await expect(page.getByText('is being processed')).toBeVisible();
    await expect(viewer(page)).toHaveAttribute('data-loaded', 'true', { timeout: 20_000 });
    expect(api.state.uploads).toEqual([{ filename: 'assembly.step', replace: false }]);

    await expect(partRows(page)).toHaveText([/Assembly/, /Assembly\.2/, /Assembly\.3/]);
    await expect(partRows(page).first()).toContainText('21.84 × 4.48 × 21.84 mm');
    await expect(steps.getByRole('link')).toHaveCount(6);
    await expect(page.getByText('assembly.step')).toBeVisible();
  });

  test('REQ-SI-024 to 026: the preview shows the model, the selection and the axes', async ({
    page,
  }) => {
    // The model may take up to 20 s to load and the click loop up to 7 × 2 s when every point
    // misses; with three times the default timeout a miss ends at `expect(picked)`, not in a
    // timeout (#28).
    test.slow();
    await stubSetupApi(page, {
      exists: true,
      name: 'O-ring seal',
      hasGeometry: true,
      filename: 'assembly.step',
    });
    await page.goto(`/setups/${SETUP_ID}/geometry`);
    await expect(viewer(page)).toHaveAttribute('data-loaded', 'true', { timeout: 20_000 });
    await expect(viewer(page)).toHaveAttribute('data-selected-body', '');

    const canvas = viewer(page).getByRole('img', { name: /3D preview/ });
    await expect(canvas).toHaveAccessibleName(
      '3D preview of the parts Assembly, Assembly.2, Assembly.3',
    );
    await expect(viewer(page).getByLabel('Axes of the model: x, y, z')).toBeVisible();

    // The list selects in the preview …
    await partRows(page).nth(1).click();
    await expect(viewer(page)).toHaveAttribute('data-selected-body', BODY_IDS[1]);
    await expect(partRows(page).nth(1)).toHaveAttribute('aria-selected', 'true');

    // … Escape clears it …
    await page.keyboard.press('Escape');
    await expect(viewer(page)).toHaveAttribute('data-selected-body', '');

    // … the keyboard works without the preview (REQ-SI-095) …
    await partRows(page).first().focus();
    await page.keyboard.press('ArrowDown');
    await page.keyboard.press('Enter');
    await expect(viewer(page)).toHaveAttribute('data-selected-body', BODY_IDS[1]);
    await page.keyboard.press('Escape');
    await expect(viewer(page)).toHaveAttribute('data-selected-body', '');

    // … and a click on the model in the preview selects a row. The selection reaches the
    // attribute after the next change detection, not with the click itself, so each point
    // waits for it; reading it at once failed on a busy machine (#28).
    const box = (await canvas.boundingBox())!;
    let picked = false;
    for (const [fx, fy] of [
      [0.5, 0.5],
      [0.5, 0.4],
      [0.5, 0.6],
      [0.35, 0.5],
      [0.65, 0.5],
      [0.3, 0.45],
      [0.7, 0.55],
    ]) {
      await page.mouse.click(box.x + box.width * fx, box.y + box.height * fy);
      picked = await expect(viewer(page))
        .not.toHaveAttribute('data-selected-body', '', { timeout: 2_000 })
        .then(() => true)
        .catch(() => false);
      if (picked) {
        break;
      }
    }
    expect(picked).toBe(true);
    await expect(
      page.getByRole('listbox', { name: 'Parts' }).locator('[aria-selected="true"]'),
    ).toHaveCount(1);

    // A drag turns the view and does not change the selection.
    const before = await viewer(page).getAttribute('data-selected-body');
    await page.mouse.move(box.x + 20, box.y + 20);
    await page.mouse.down();
    await page.mouse.move(box.x + 120, box.y + 80, { steps: 5 });
    await page.mouse.up();
    await expect(viewer(page)).toHaveAttribute('data-selected-body', before!);
    await viewer(page).getByRole('button', { name: 'Reset view' }).click();

    // Below 960 px the preview moves above the panel; its overlays stay inside it.
    await page.setViewportSize({ width: 700, height: 1000 });
    const frame = (await viewer(page).boundingBox())!;
    const axes = (await viewer(page).getByLabel('Axes of the model: x, y, z').boundingBox())!;
    expect(axes.y).toBeGreaterThanOrEqual(frame.y);
    expect(axes.y + axes.height).toBeLessThanOrEqual(frame.y + frame.height);
    const heading = (await page
      .getByRole('heading', { level: 2, name: 'Geometry' })
      .boundingBox())!;
    expect(frame.y + frame.height).toBeLessThanOrEqual(heading.y); // above the panel, not over it
    expect(frame.y).toBeLessThan(
      (await page.getByRole('listbox', { name: 'Parts' }).boundingBox())!.y,
    );
    await expect(page.getByRole('radiogroup', { name: 'Colour theme' })).toBeInViewport({
      ratio: 1,
    });
  });

  test('REQ-SI-022, REQ-SI-023, SC-006: a part name is kept after a reload; a taken name is refused', async ({
    page,
  }) => {
    await stubSetupApi(page, {
      exists: true,
      name: 'O-ring seal',
      hasGeometry: true,
      filename: 'assembly.step',
    });
    await page.goto(`/setups/${SETUP_ID}/geometry`);
    const third = page.getByLabel('Name of part Assembly.3');
    await third.fill('O-Ring');
    await third.press('Enter');
    await expect(partRows(page).nth(2)).toContainText('O-Ring');

    await page.reload();
    await expect(page.getByLabel('Name of part O-Ring')).toHaveValue('O-Ring');

    const second = page.getByLabel('Name of part Assembly.2');
    await second.fill('o-ring');
    await second.blur();
    await expect(page.getByText('Another part is already named "o-ring".')).toBeVisible();
    await expect(partRows(page).nth(1)).toContainText('Assembly.2');
  });

  test('REQ-SI-011, REQ-SI-012: refused files show the reason in the upload zone', async ({
    page,
  }) => {
    await stubSetupApi(page, { exists: true, name: 'O-ring seal' });
    await page.goto(`/setups/${SETUP_ID}/geometry`);
    await fileInput(page).setInputFiles({ ...STEP_FILE, name: 'parasolid.x_t' });
    await expect(page.getByText('Parasolid files (.x_t) are not supported.')).toBeVisible();
    await fileInput(page).setInputFiles({ ...STEP_FILE, name: 'not_step_content.stp' });
    await expect(page.getByText('The file is not a readable STEP file.')).toBeVisible();
    await expect(viewer(page)).toHaveAttribute('data-loaded', 'false');
  });

  test('REQ-SI-016: a failed import shows the reason and "Upload again"', async ({ page }) => {
    await stubSetupApi(page, {
      exists: true,
      name: 'O-ring seal',
      pendingFile: 'open.igs',
      failure: 'The file contains surfaces that do not form a closed part.',
    });
    await page.goto(`/setups/${SETUP_ID}/geometry`);
    await expect(page.getByText('surfaces that do not form a closed part')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Upload again' })).toBeVisible();
  });

  for (const theme of ['light', 'dark'] as const) {
    test(`REQ-SI-104, REQ-SI-105: a failed upload beside a geometry is a note that can be dismissed (${theme})`, async ({
      page,
    }) => {
      await presetPreference(page, theme);
      await stubSetupApi(page, {
        exists: true,
        name: 'O-ring seal',
        hasGeometry: true,
        filename: 'assembly.step',
        pendingFile: 'open.igs',
        failure: 'The file contains surfaces that do not form a closed part.',
      });
      await page.goto(`/setups/${SETUP_ID}/geometry`);
      const note = page.getByRole('status').filter({ hasText: 'open.igs' });
      await expect(note).toContainText('do not form a closed part');
      await expect(note).toContainText('previous geometry is still in use');
      await expect(page.getByRole('alert').filter({ hasText: 'closed part' })).toHaveCount(0);
      await expect(viewer(page)).toHaveAttribute('data-loaded', 'true', { timeout: 20_000 });
      const results = await new AxeBuilder({ page })
        .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
        .analyze();
      expect(results.violations).toEqual([]);

      await page.getByRole('button', { name: 'Dismiss' }).click();
      await expect(page.getByText('do not form a closed part')).toHaveCount(0);
      await page.reload();
      await expect(viewer(page)).toHaveAttribute('data-loaded', 'true', { timeout: 20_000 });
      await expect(page.getByText('do not form a closed part')).toHaveCount(0);
      await expect(page.getByRole('button', { name: 'Replace file' })).toBeVisible();
    });
  }

  test('REQ-SI-018: replacing a geometry needs a confirmation', async ({ page }) => {
    const api = await stubSetupApi(page, {
      exists: true,
      name: 'O-ring seal',
      hasGeometry: true,
      filename: 'assembly.step',
    });
    await page.goto(`/setups/${SETUP_ID}/geometry`);
    await expect(viewer(page)).toHaveAttribute('data-loaded', 'true', { timeout: 20_000 });

    await fileInput(page).setInputFiles({ ...STEP_FILE, name: 'second.step' });
    await page.getByRole('dialog').getByRole('button', { name: 'Cancel' }).click();
    // The dialog leaves with an animation; the next one must not open beside it.
    await expect(page.getByRole('dialog')).toHaveCount(0);
    expect(api.state.uploads).toEqual([]);

    await fileInput(page).setInputFiles({ ...STEP_FILE, name: 'second.step' });
    await page.getByRole('dialog').getByRole('button', { name: 'Replace' }).click();
    await expect(page.getByText('second.step').first()).toBeVisible();
    await expect
      .poll(() => api.state.uploads)
      .toEqual([{ filename: 'second.step', replace: true }]);
    await expect(page.locator('.file-info')).toContainText('second.step', { timeout: 20_000 });
  });

  test('REQ-SI-002, REQ-SI-094: rename the setup in the workspace; routes survive a reload; unknown ones are not found', async ({
    page,
  }) => {
    await stubSetupApi(page, {
      exists: true,
      name: 'O-ring seal',
      hasGeometry: true,
      filename: 'assembly.step',
    });
    await page.goto(`/setups/${SETUP_ID}`);
    await expect(page).toHaveURL(`/setups/${SETUP_ID}/geometry`);

    await page.getByRole('button', { name: 'Rename setup' }).click();
    await page.getByRole('dialog').getByLabel('Name').fill('Seal, 4 mm mounting');
    await page.getByRole('dialog').getByRole('button', { name: 'Rename' }).click();
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Seal, 4 mm mounting');
    await page.reload();
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Seal, 4 mm mounting');

    await page
      .getByRole('navigation', { name: 'Steps' })
      .getByRole('link', { name: /Materials/ })
      .click();
    await expect(page).toHaveURL(`/setups/${SETUP_ID}/materials`);
    await page.reload();
    await expect(page).toHaveURL(`/setups/${SETUP_ID}/materials`);
    await expect(page.getByRole('heading', { level: 2, name: 'Materials' })).toBeVisible();
    await expect(partRows(page)).toHaveCount(3); // the part list stays in every step

    await page.goto(`/setups/${SETUP_ID}/nonsense`);
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Page not found');
    await page.goto('/setups/99999999-9999-4999-8999-999999999999/geometry');
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Page not found');
  });

  for (const theme of ['light', 'dark'] as const) {
    test(`REQ-FE-011: no accessibility violations on the setup screens in ${theme} theme`, async ({
      page,
    }) => {
      await presetPreference(page, theme);
      await stubSetupApi(page, {
        exists: true,
        name: 'O-ring seal',
        hasGeometry: true,
        filename: 'assembly.step',
      });
      for (const route of ['/setups', `/setups/${SETUP_ID}/geometry`]) {
        await page.goto(route);
        await page.waitForLoadState('networkidle');
        if (route !== '/setups') {
          await expect(viewer(page)).toHaveAttribute('data-loaded', 'true', { timeout: 20_000 });
        }
        expect(await shownTheme(page)).toBe(theme);
        const results = await new AxeBuilder({ page })
          .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
          .analyze();
        expect(
          results.violations.map((v) => ({
            rule: v.id,
            nodes: v.nodes.map((n) => n.target.join(' ')),
          })),
        ).toEqual([]);
      }
    });
  }
});
