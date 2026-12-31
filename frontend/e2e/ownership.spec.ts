import { expect, test } from '@playwright/test';
import { StubAccount, presetPreference, shownTheme, stubSignedIn, wcagViolations } from './helpers';
import { SETUP_ID, STEEL_ID, referenceCase, stubSetupApi } from './setup-api-stub';

/** All of it, but for the half pixel a scroll position cannot reach (see materials.spec.ts). */
const IN_VIEW = 0.95;

/** Bert looks at Anna's setup (spec 006, User Story 2). */
const BERT: StubAccount = { sign_in_name: 'bert@example.com', display_name: 'Bert Example' };
const ANNAS_SETUP = { ...referenceCase(), owner: 'Anna Example', mine: false };
const STEPS = ['geometry', 'materials', 'loads', 'interactions', 'mesh', 'readiness'];

test.describe("US2: another user's setup is read-only", () => {
  test.beforeEach(async ({ page }) => {
    await stubSignedIn(page, BERT);
    await stubSetupApi(page, ANNAS_SETUP, BERT.display_name);
  });

  test(
    "REQ-OW-032, REQ-OW-035, REQ-OW-036: the list shows Anna's setup only with the switch on",
    { tag: '@cross-browser' },
    async ({ page }) => {
      await page.goto('/setups');
      await expect(page.locator('[data-no-own-items]')).toContainText(
        'You have no setups of your own yet',
      );
      await expect(page.getByRole('link', { name: 'O-ring reference' })).toHaveCount(0);

      await page.getByRole('switch', { name: "Show everyone's" }).click();
      const row = page.getByRole('row', { name: /O-ring reference/ });
      await expect(row).toContainText('Anna Example');
      await expect(row.getByRole('button')).toHaveCount(1);
      await expect(row.getByRole('button', { name: 'Duplicate O-ring reference' })).toBeVisible();
      expect(await wcagViolations(page)).toEqual([]);
    },
  );

  test(
    'REQ-OW-033: the workspace is read-only, names the owner and has no axe violations',
    { tag: '@cross-browser' },
    async ({ page }) => {
      await page.goto(`/setups/${SETUP_ID}/loads`);
      const banner = page.locator('[data-read-only]');
      await expect(banner).toContainText('This setup belongs to Anna Example.');
      await expect(page.getByRole('button', { name: 'Rename setup' })).toHaveCount(0);
      await expect(page.locator('app-loads-step [data-part]')).toHaveCount(3);
      // The fixation checkboxes stay focusable and are disabled with aria-disabled.
      await expect(
        page.locator('app-loads-step input:enabled:not([aria-disabled="true"])'),
      ).toHaveCount(0);
      await expect(page.locator('app-loads-step select:enabled')).toHaveCount(0);
      // mat-select is not a native control: the disabled fieldset does not reach it.
      await expect(
        page.locator('app-loads-step mat-select:not([aria-disabled="true"])'),
      ).toHaveCount(0);
      await expect(page.getByRole('button', { name: /^Remove/ })).toHaveCount(0);
      // Part selection still works.
      const option = page.getByRole('listbox', { name: 'Parts' }).getByRole('option').nth(2);
      await option.click();
      await expect(option).toHaveAttribute('aria-selected', 'true');
      expect(await wcagViolations(page)).toEqual([]);

      await page.getByRole('link', { name: 'Interactions', exact: true }).click();
      await expect(page.getByLabel(/^Friction between/).first()).toBeDisabled();
      await expect(page.getByRole('button', { name: /Add contact|Delete contact/ })).toHaveCount(0);
      expect(await wcagViolations(page)).toEqual([]);
    },
  );

  // REQ-FE-011 and contracts/ui-screens.md (Tests): every step, read-only, in both themes.
  for (const theme of ['light', 'dark'] as const) {
    for (const step of STEPS) {
      test(
        `REQ-OW-033, REQ-FE-011: the read-only ${step} step has no axe violations (${theme})`,
        { tag: '@cross-browser' },
        async ({ page }) => {
          await presetPreference(page, theme);
          await page.goto(`/setups/${SETUP_ID}/${step}`);
          await expect(page.locator('[data-read-only]')).toContainText('Anna Example');
          await expect(page.locator('app-model-viewer')).toHaveAttribute('data-loaded', 'true', {
            timeout: 20_000,
          });
          expect(await shownTheme(page)).toBe(theme);
          expect(await wcagViolations(page)).toEqual([]);
        },
      );
    }
  }

  test('REQ-OW-003, REQ-OW-033: Duplicate opens an own copy that can be changed', async ({
    page,
  }) => {
    await page.goto(`/setups/${SETUP_ID}/geometry`);
    await page.locator('[data-read-only]').getByRole('button', { name: 'Duplicate' }).click();
    await expect(page).toHaveURL(/\/setups\/11111111-1111-4111-8111-000000000001\/geometry$/);
    await expect(page.locator('[data-read-only]')).toHaveCount(0);
    await expect(page.getByRole('button', { name: 'Rename setup' })).toBeVisible();
    await expect(page.getByLabel('Name of part Housing')).toBeEnabled();

    await page.goto('/setups');
    const copy = page.getByRole('row', { name: /O-ring reference copy/ });
    await expect(copy).toContainText('Bert Example');
    await expect(copy.getByRole('button', { name: 'Delete O-ring reference copy' })).toBeVisible();
  });
});

test.describe("US1: another user's material can be copied, not changed", () => {
  test.beforeEach(async ({ page }) => {
    await stubSignedIn(page, BERT);
    const stub = await stubSetupApi(page, {}, BERT.display_name);
    const steel = stub.state.materials.find((m) => m.material_id === STEEL_ID);
    if (!steel) {
      throw new Error('no predefined steel in the stub');
    }
    stub.state.materials.push({
      ...steel,
      material_id: 'cccccccc-0000-4000-8000-0000000000aa',
      name: 'NBR 70',
      model: 'neo_hooke',
      density_kg_m3: 1250,
      parameters: { c10_mpa: 0.92, bulk_modulus_mpa: 183 },
      predefined: false,
      owner_display_name: 'Anna Example',
      may_change: false,
    });
  });

  test(
    "REQ-OW-030, REQ-OW-031, REQ-OW-035, REQ-OW-036: Bert sees Anna's NBR 70 only with the switch and can only copy it",
    { tag: '@cross-browser' },
    async ({ page }) => {
      const row = (name: string) =>
        page.getByRole('row').filter({ has: page.getByRole('rowheader', { name }) });
      await page.goto('/materials');
      await expect(page.locator('[data-no-own-items]')).toContainText(
        'You have no materials of your own yet',
      );
      await expect(page.getByRole('rowheader')).toHaveText([/Rubber 50 Shore A/, /Steel/]);

      await page.getByRole('switch', { name: "Show everyone's" }).click();
      const annas = row('NBR 70');
      await expect(annas).toContainText('Anna Example');
      // Copy, and the history from its action and from "last changed" (REQ-CH-070).
      await expect(annas.getByRole('button')).toHaveCount(3);
      await expect(annas.getByRole('button', { name: 'Copy NBR 70' })).toBeVisible();
      await expect(annas.getByRole('button', { name: /^(Edit|Delete)/ })).toHaveCount(0);
      expect(await wcagViolations(page)).toEqual([]);

      // REQ-OW-003: the copy is Bert's own, to change and delete.
      await annas.getByRole('button', { name: 'Copy NBR 70' }).click();
      const copy = row('NBR 70 copy');
      await expect(copy).toContainText('Bert Example');
      await expect(copy.getByRole('button', { name: /^(Edit|Delete)/ })).toHaveCount(2);
      await expect(page.locator('[data-no-own-items]')).toHaveCount(0);
      expect(await wcagViolations(page)).toEqual([]);
    },
  );

  test(
    "REQ-OW-037: a name taken by Anna's material names her, and the switch while it is hidden",
    { tag: '@cross-browser' },
    async ({ page }) => {
      await page.goto('/materials');
      await expect(page.getByRole('rowheader', { name: 'NBR 70' })).toHaveCount(0);
      await page.getByRole('button', { name: 'New material' }).click();
      const dialog = page.getByRole('dialog');
      await dialog.getByLabel('Name').fill('nbr 70');
      await dialog.getByLabel('Density').fill('1250');
      await dialog.getByLabel(/^Young/).fill('10');
      await dialog.getByLabel(/^Poisson/).fill('0.49');
      await dialog.getByRole('button', { name: 'Save' }).click();
      await expect(dialog.getByRole('alert')).toHaveText(
        'This name is used by a material of Anna Example. Turn on "Show everyone\'s" to see it, or choose a different name.',
      );
      expect(await wcagViolations(page)).toEqual([]);

      // With the switch on the material is listed: the owner is still named, the switch is not.
      await dialog.getByRole('button', { name: 'Cancel' }).click();
      await page.getByRole('switch', { name: "Show everyone's" }).click();
      await page.getByRole('button', { name: 'New material' }).click();
      await dialog.getByLabel('Name').fill('NBR 70');
      await dialog.getByLabel('Density').fill('1250');
      await dialog.getByLabel(/^Young/).fill('10');
      await dialog.getByLabel(/^Poisson/).fill('0.49');
      await dialog.getByRole('button', { name: 'Save' }).click();
      await expect(dialog.getByRole('alert')).toHaveText(
        'This name is used by a material of Anna Example. Choose a different name.',
      );

      // REQ-OW-038: from the message straight to Anna's material; nothing is saved.
      await dialog.getByRole('button', { name: 'Discard and show it' }).click();
      await expect(dialog).toHaveCount(0);
      const shown = page.locator('tbody tr[aria-current="true"]');
      await expect(shown).toHaveCount(1);
      await expect(shown.getByRole('rowheader')).toContainText('NBR 70');
      await expect(shown).toBeFocused();
      await expect(page.getByRole('switch', { name: "Show everyone's" })).toBeChecked();
      expect(await wcagViolations(page)).toEqual([]);
    },
  );

  test(
    'REQ-SI-109, REQ-OW-038: on a phone the message and "Discard and show it" are in view',
    { tag: '@cross-browser' },
    async ({ page }) => {
      await page.setViewportSize({ width: 375, height: 667 });
      await page.goto('/materials');
      await page.getByRole('button', { name: 'New material' }).click();
      const dialog = page.getByRole('dialog');
      await dialog.getByLabel('Name').fill('nbr 70');
      await dialog.getByLabel('Density').fill('1250');
      await dialog.getByLabel(/^Young/).fill('10');
      await dialog.getByLabel(/^Poisson/).fill('0.49');
      await dialog.getByLabel('Name').scrollIntoViewIfNeeded();
      await dialog.getByRole('button', { name: 'Save' }).click();
      const action = dialog.getByRole('button', { name: 'Discard and show it' });
      await expect(action).toBeInViewport({ ratio: IN_VIEW });
      await expect(dialog.getByRole('alert')).toBeInViewport({ ratio: IN_VIEW });
    },
  );
});
