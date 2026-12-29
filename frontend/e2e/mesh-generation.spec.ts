import { expect, test } from '@playwright/test';
import { presetPreference, shownTheme, stubSignedIn, wcagViolations } from './helpers';
import { SETUP_ID, referenceCase, stubSetupApi } from './setup-api-stub';

/**
 * Mesh step generate / stats / mesh-view controls with API stubbed (REQ-ME-063, REQ-ME-065).
 */
test.describe('Mesh generation (stubbed)', () => {
  test('REQ-ME-063: generate control on Mesh step when setup is ready', async ({ page }) => {
    await stubSignedIn(page);
    await stubSetupApi(page, referenceCase());
    await page.goto(`/setups/${SETUP_ID}/mesh`);
    await expect(page.getByRole('heading', { name: 'Mesh', exact: true })).toBeVisible();
    const generate = page.getByRole('button', { name: 'Generate mesh' });
    await expect(generate).toBeVisible();
    await expect(generate).toBeEnabled();
    await generate.click();
    await expect(page.getByText(/1200/)).toBeVisible();
  });

  test('REQ-ME-013: a refused start says why and starts nothing', async ({ page }) => {
    const reason =
      'A prescribed movement or force is not along the revolution axis. This version meshes only a sector.';
    await stubSignedIn(page);
    await stubSetupApi(page, { ...referenceCase(), meshRefusal: reason });
    await page.goto(`/setups/${SETUP_ID}/mesh`);
    await page.getByRole('button', { name: 'Generate mesh' }).click();
    await expect(page.getByRole('alert').filter({ hasText: reason })).toBeVisible();
    await expect(page.getByText('No mesh yet.')).toBeVisible();
  });

  test('REQ-ME-024: the owner dismisses a failure note', async ({ page }) => {
    await stubSignedIn(page);
    await stubSetupApi(page, {
      ...referenceCase(),
      mesh: {
        state: 'failed',
        preview_available: false,
        may_change: true,
        failure_detail: 'Could not mesh part O-Ring.',
        parts: [],
      },
    });
    await page.goto(`/setups/${SETUP_ID}/mesh`);
    await expect(page.getByRole('alert').filter({ hasText: 'Could not mesh' })).toBeVisible();
    await page.getByRole('button', { name: 'Dismiss failure note' }).click();
    await expect(page.getByText('Could not mesh part O-Ring.')).toHaveCount(0);
  });

  test('REQ-ME-065: mesh view mode toggle is keyboard reachable when preview exists', async ({
    page,
  }) => {
    await stubSignedIn(page);
    await stubSetupApi(page, {
      ...referenceCase(),
      mesh: {
        state: 'ready',
        kind: 'sector',
        sector_angle_deg: 3,
        total_elements: 100,
        total_nodes: 80,
        preview_available: true,
        may_change: true,
        parts: [],
      },
    });
    await page.goto(`/setups/${SETUP_ID}/mesh`);
    const meshEdges = page.getByRole('button', { name: 'Mesh edges' });
    await expect(meshEdges).toBeVisible();
    await meshEdges.focus();
    await expect(meshEdges).toBeFocused();
  });

  for (const theme of ['light', 'dark'] as const) {
    test(
      `REQ-ME-065: the Mesh step with a mesh has no WCAG 2.1 AA violations and works by keyboard in ${theme} theme`,
      { tag: '@cross-browser' },
      async ({ page }) => {
        const stats = (name: string, below: number) => ({
          part_id: `part-${name}`,
          part_name: name,
          max_mesh_size_mm: 0.4,
          element_count: 400,
          node_count: 300,
          element_types: { hex8: 380, penta6: 20 },
          quality_min: 0.12,
          quality_mean: 0.7,
          quality_below_threshold: below,
        });
        await stubSignedIn(page);
        await presetPreference(page, theme);
        await stubSetupApi(page, {
          ...referenceCase(),
          mesh: {
            state: 'out_of_date',
            kind: 'sector',
            sector_angle_deg: 3,
            total_elements: 1200,
            total_nodes: 900,
            preview_available: true,
            may_change: true,
            out_of_date_reason: 'The maximum mesh size of O-Ring has changed.',
            failure_detail: 'Could not mesh part O-Ring.',
            parts: [stats('Housing', 0), stats('O-Ring', 3)],
          },
        });
        await page.goto(`/setups/${SETUP_ID}/mesh`);
        await expect(page.getByText('below the quality threshold')).toBeVisible();

        // The mesh view and the part list work without a mouse (REQ-ME-042, REQ-ME-065).
        const meshEdges = page.getByRole('button', { name: 'Mesh edges' });
        await meshEdges.focus();
        await page.keyboard.press('Enter');
        await expect(meshEdges).toHaveAttribute('aria-pressed', 'true');
        await expect(page.locator('app-model-viewer')).toHaveAttribute('data-loaded', 'true', {
          timeout: 20_000,
        });
        const show = page.getByRole('checkbox', { name: 'Show O-Ring' });
        await show.focus();
        await page.keyboard.press('Space');
        await expect(show).not.toBeChecked();

        expect(await shownTheme(page)).toBe(theme);
        expect(await wcagViolations(page)).toEqual([]);
      },
    );
  }
});
