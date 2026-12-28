import { expect, test } from '@playwright/test';
import { stubSignedIn } from './helpers';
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
});
