import { Page, expect, test } from '@playwright/test';
import { presetPreference, stubSignedIn } from './helpers';
import { SETUP_ID, referenceCase, stubSetupApi } from './setup-api-stub';

// Spec 007, the design language of issue 53. These checks read computed styles in a real
// browser; whether the look is right is decided by a person in the pull request (SC-004).

const themes = ['light', 'dark'] as const;
const STEPS = ['geometry', 'materials', 'loads', 'interactions', 'mesh', 'readiness'];
const PART_STEPS = ['geometry', 'materials', 'loads', 'interactions', 'mesh'];
const ROUTES = ['/setups', '/materials', ...STEPS.map((s) => `/setups/${SETUP_ID}/${s}`)];

test.beforeEach(async ({ page }) => {
  await stubSignedIn(page);
  await stubSetupApi(page, referenceCase());
});

async function open(page: Page, route: string, theme: string): Promise<void> {
  await presetPreference(page, theme);
  await page.goto(route);
  await page.waitForLoadState('networkidle');
  if (route.includes(SETUP_ID)) {
    await expect(page.locator('app-model-viewer')).toHaveAttribute('data-loaded', 'true', {
      timeout: 20_000,
    });
  }
}

/** The colour a theme token resolves to, as `rgb(...)` (empty when the token is missing). */
async function token(page: Page, name: string): Promise<string> {
  return page.evaluate((name) => {
    if (!getComputedStyle(document.documentElement).getPropertyValue(name).trim()) {
      return '';
    }
    const probe = document.createElement('span');
    probe.style.color = `var(${name})`;
    document.body.append(probe);
    const color = getComputedStyle(probe).color;
    probe.remove();
    return color;
  }, name);
}

/** WCAG contrast ratio of two `rgb(...)` colours. */
function contrast(a: string, b: string): number {
  const lum = (c: string) => {
    const [r, g, b] = (c.match(/[\d.]+/g) ?? []).slice(0, 3).map((v) => {
      const s = Number(v) / 255;
      return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

/** Clicks a part in the workspace's Parts list, so it becomes the selected part. */
async function selectFirstPart(page: Page): Promise<void> {
  await page.getByRole('listbox', { name: 'Parts' }).getByRole('option').first().click();
  await expect(
    page.getByRole('listbox', { name: 'Parts' }).getByRole('option', { selected: true }),
  ).toHaveCount(1);
}

// All of these checks depend on how a browser renders styles, so they also run in Firefox and
// WebKit on pull requests (tag @cross-browser, since pull request 68).
test.describe('Spec 007: design language', { tag: '@cross-browser' }, () => {
  for (const theme of themes) {
    test(`REQ-DL-001, REQ-DL-002, REQ-DL-012: sidebar on the left with the name block (${theme})`, async ({
      page,
    }) => {
      await open(page, '/setups', theme);
      const sidebar = page.locator('.app-header');
      const box = await sidebar.boundingBox();
      const viewport = page.viewportSize();
      expect(box?.x).toBe(0);
      expect(box?.width).toBeLessThan(320);
      expect(box?.height).toBeGreaterThanOrEqual((viewport?.height ?? 0) - 1);

      const links = page.getByRole('navigation', { name: 'Main' }).getByRole('link');
      const first = await links.nth(0).boundingBox();
      const second = await links.nth(1).boundingBox();
      expect(second?.y).toBeGreaterThan(first?.y ?? 0); // stacked, not in a row

      const title = page.locator('.app-title');
      expect(await title.evaluate((e) => getComputedStyle(e).backgroundColor)).toBe(
        await token(page, '--app-brand'),
      );
      const current = page.locator('.app-nav a.current');
      expect(await current.evaluate((e) => getComputedStyle(e).color)).toBe(
        await token(page, '--mat-sys-primary'),
      );
    });

    test(`REQ-DL-003, REQ-DL-013: grid background and semi-bold headings (${theme})`, async ({
      page,
    }) => {
      await open(page, '/materials', theme);
      const body = await page.evaluate(() => {
        const s = getComputedStyle(document.body);
        return { image: s.backgroundImage, color: s.backgroundColor };
      });
      expect(body.image).toContain('url(');
      expect(body.color).toBe(await token(page, '--app-page'));
      expect(
        await page
          .locator('h1')
          .first()
          .evaluate((e) => getComputedStyle(e).fontWeight),
      ).toBe('600');
    });

    for (const route of ROUTES) {
      test(`REQ-DL-004: no text directly on the page background on ${route} (${theme})`, async ({
        page,
      }) => {
        await open(page, route, theme);
        const bare = await page.evaluate(() => {
          const found: string[] = [];
          const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
          for (let node = walker.nextNode(); node; node = walker.nextNode()) {
            const text = node.textContent?.trim();
            const parent = node.parentElement;
            if (!text || !parent || !parent.checkVisibility({ visibilityProperty: true })) {
              continue;
            }
            if (parent.closest('script, style, [hidden], .cdk-visually-hidden')) {
              continue;
            }
            // The nearest ancestor that paints a background is the text's surface.
            let surface: Element | null = parent;
            while (surface && surface !== document.body) {
              const s = getComputedStyle(surface);
              const transparent = /rgba\(.*,\s*0\)$|transparent/.test(s.backgroundColor);
              if (!transparent || s.backgroundImage !== 'none') {
                break;
              }
              surface = surface.parentElement;
            }
            if (!surface || surface === document.body) {
              found.push(text.slice(0, 40));
            }
          }
          return found;
        });
        expect(bare).toEqual([]);
      });
    }

    test(`REQ-DL-006, REQ-DL-007: workspace cards and the Back/Next bar (${theme})`, async ({
      page,
    }) => {
      await open(page, `/setups/${SETUP_ID}/materials`, theme);
      const card = await token(page, '--app-card');
      const bg = (selector: string) =>
        page
          .locator(selector)
          .first()
          .evaluate((e) => getComputedStyle(e).backgroundColor);
      expect(await bg('app-setup-workspace > .head')).toBe(card);
      expect(await bg('app-setup-workspace > nav[aria-label="Steps"]')).toBe(card);
      expect(await bg('app-setup-workspace .panel')).toBe(card);

      const footer = page.locator('.step-footer');
      expect(await footer.evaluate((e) => getComputedStyle(e).position)).toBe('sticky');
      expect(await bg('.step-footer')).toBe(card);
      const panel = await page.locator('app-setup-workspace .panel').boundingBox();
      const bar = await footer.boundingBox();
      // The bar spans the full width of the step card.
      expect(Math.round(bar?.width ?? 0)).toBe(Math.round((panel?.width ?? 0) - 2));
    });

    for (const step of PART_STEPS) {
      test(`REQ-DL-008: the selected part has the honey outline on ${step} (${theme})`, async ({
        page,
      }) => {
        await open(page, `/setups/${SETUP_ID}/${step}`, theme);
        await selectFirstPart(page);
        const outline = await token(page, '--app-selected-outline');
        expect(outline).not.toBe('');

        const selected = page.locator(`app-${step}-step .selected`);
        await expect(selected).toHaveCount(1);
        const style = await selected.evaluate((e) => {
          const s = getComputedStyle(e);
          // Firefox rounds outline widths to whole device pixels (2px is 1.6px at 125 %).
          const width = parseFloat(s.outlineWidth) * devicePixelRatio;
          return {
            style: s.outlineStyle,
            width: Math.round(width) === Math.floor(2 * devicePixelRatio) ? '2px' : s.outlineWidth,
            color: s.outlineColor,
          };
        });
        expect(style).toEqual({ style: 'solid', width: '2px', color: outline });

        const others = await page
          .locator(`app-${step}-step :is(.part, .parts li, .contacts li):not(.selected)`)
          .evaluateAll((els) => els.map((e) => getComputedStyle(e).outlineStyle));
        expect(others.every((s) => s === 'none')).toBe(true);
      });
    }

    test(`REQ-DL-011: focus stays teal inside the selected part (${theme})`, async ({ page }) => {
      await open(page, `/setups/${SETUP_ID}/mesh`, theme);
      await selectFirstPart(page);
      const selected = page.locator('app-mesh-step .selected');
      await selected.getByRole('textbox').focus();
      expect(await selected.evaluate((e) => getComputedStyle(e).outlineColor)).toBe(
        await token(page, '--app-selected-outline'),
      );
      const ring = await selected
        .locator('.mdc-notched-outline__leading')
        .evaluate((e) => getComputedStyle(e).borderTopColor);
      expect(ring).toBe(await token(page, '--mat-sys-primary'));
    });

    test(`REQ-DL-012: the current step tab is marked in teal (${theme})`, async ({ page }) => {
      await open(page, `/setups/${SETUP_ID}/loads`, theme);
      const tab = page.locator('.steps a.current');
      expect(await tab.evaluate((e) => getComputedStyle(e).borderBottomColor)).toBe(
        await token(page, '--mat-sys-primary'),
      );
    });

    test(`REQ-DL-015: dropdown option lists have square corners (${theme})`, async ({ page }) => {
      await open(page, `/setups/${SETUP_ID}/materials`, theme);
      const select = page.locator('app-materials-step').getByRole('combobox').first();
      await select.click();
      // The option list the dropdown controls (not the workspace's Parts list).
      await expect(select).toHaveAttribute('aria-expanded', 'true');
      const panel = page.locator(`#${await select.getAttribute('aria-controls')}`);
      await expect(panel).toBeVisible();
      const radii = await panel.evaluate((e) => {
        const s = getComputedStyle(e);
        return [
          s.borderTopLeftRadius,
          s.borderTopRightRadius,
          s.borderBottomRightRadius,
          s.borderBottomLeftRadius,
        ];
      });
      expect(radii).toEqual(['0px', '0px', '0px', '0px']);
    });

    test(`REQ-DL-018: the palette's accents meet the contrast ratios (${theme})`, async ({
      page,
    }) => {
      await open(page, '/setups', theme);
      const card = await token(page, '--app-card');
      expect(contrast(await token(page, '--app-selected-outline'), card)).toBeGreaterThanOrEqual(3);
      expect(contrast(await token(page, '--mat-sys-primary'), card)).toBeGreaterThanOrEqual(4.5);
      expect(contrast(await token(page, '--mat-sys-on-surface'), card)).toBeGreaterThanOrEqual(4.5);
      expect(
        contrast(await token(page, '--mat-sys-on-surface-variant'), card),
      ).toBeGreaterThanOrEqual(4.5);
      expect(
        contrast(await token(page, '--app-on-brand'), await token(page, '--app-brand')),
      ).toBeGreaterThanOrEqual(4.5);
    });
  }

  test('REQ-DL-017: switching the theme changes the palette without a reload', async ({ page }) => {
    await open(page, '/materials', 'light');
    const pageColor = () => page.evaluate(() => getComputedStyle(document.body).backgroundColor);
    const light = await pageColor();
    const lightGrid = await page.evaluate(() => getComputedStyle(document.body).backgroundImage);
    await page.getByRole('radio', { name: 'Dark' }).click();
    await expect.poll(pageColor).not.toBe(light);
    expect(await pageColor()).toBe(await token(page, '--app-page'));
    expect(await page.evaluate(() => getComputedStyle(document.body).backgroundImage)).not.toBe(
      lightGrid,
    );
  });

  /** Hue of an `rgb(...)` colour in degrees. */
  function hue(c: string): number {
    const [r, g, b] = (c.match(/[\d.]+/g) ?? []).slice(0, 3).map((v) => Number(v) / 255);
    const max = Math.max(r, g, b);
    const d = max - Math.min(r, g, b);
    if (d === 0) return 0;
    const h = max === r ? ((g - b) / d) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
    return (h * 60 + 360) % 360;
  }

  for (const theme of themes) {
    test(`REQ-DL-010, REQ-DL-021: warnings are not drawn in honey (${theme})`, async ({ page }) => {
      await open(page, `/setups/${SETUP_ID}/readiness`, theme);
      const honey = hue(await token(page, '--app-selected-outline'));
      const warning = await token(page, '--mat-sys-tertiary');
      const distance = Math.abs(hue(warning) - honey);
      expect(Math.min(distance, 360 - distance)).toBeGreaterThan(90);
      expect(contrast(warning, await token(page, '--app-card'))).toBeGreaterThanOrEqual(4.5);

      // No element outside the selected part shows a honey text colour.
      const honeyColours = [
        await token(page, '--app-selected-outline'),
        await token(page, '--app-selected-part'),
      ];
      const offenders = await page.evaluate((honeyColours) => {
        return [...document.querySelectorAll('body *')]
          .filter((e) => !e.closest('.selected, [aria-selected="true"]'))
          .filter((e) => honeyColours.includes(getComputedStyle(e).color))
          .map((e) => e.tagName);
      }, honeyColours);
      expect(offenders).toEqual([]);
    });

    test(`REQ-DL-022: in a narrow window the sidebar becomes a top bar (${theme})`, async ({
      page,
    }) => {
      await page.setViewportSize({ width: 375, height: 800 });
      await open(page, `/setups/${SETUP_ID}/geometry`, theme);
      const header = await page.locator('.app-header').boundingBox();
      const main = await page.locator('.app-main').boundingBox();
      expect(header?.x).toBe(0);
      expect(header?.width).toBeGreaterThanOrEqual(374);
      expect(main?.y).toBeGreaterThanOrEqual((header?.y ?? 0) + (header?.height ?? 0) - 1);
      expect(main?.width).toBeGreaterThanOrEqual(374);
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      expect(overflow).toBeLessThanOrEqual(0);

      // The bar stays at the top while the page scrolls.
      await page.mouse.wheel(0, 600);
      await expect(page.getByRole('radiogroup', { name: 'Colour theme' })).toBeInViewport({
        ratio: 1,
      });
    });
  }
});
