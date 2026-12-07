import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import { openPanel, presetPreference, stubSignedIn } from './helpers';
import { SETUP_ID, referenceCase, stubSetupApi } from './setup-api-stub';

// Issue #63: the option list of a native <select> is drawn by the browser, so axe never saw
// it. Firefox drew it near-black on black in dark mode. The dropdowns are Material selects
// now: the page draws the list itself, from the theme, and axe can check it.

type Rgba = [number, number, number, number];

function parse(colour: string): Rgba {
  const parts = colour.match(/[\d.]+/g)?.map(Number) ?? [];
  return [parts[0] ?? 0, parts[1] ?? 0, parts[2] ?? 0, parts[3] ?? 1];
}

function luminance([r, g, b]: Rgba): number {
  const channel = (c: number) => {
    const s = c / 255;
    return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
}

function contrast(a: Rgba, b: Rgba): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

for (const theme of ['light', 'dark'] as const) {
  test(`REQ-FE-011: the option list of a dropdown has AA contrast in ${theme} theme (issue #63)`, async ({
    page,
  }) => {
    await stubSignedIn(page);
    await stubSetupApi(page, referenceCase());
    await presetPreference(page, theme);
    await page.goto(`/setups/${SETUP_ID}/materials`);

    const select = page.getByRole('combobox', { name: 'Material for O-Ring', exact: true });
    await select.click();
    const panel = openPanel(page);
    await expect(panel.getByRole('option')).not.toHaveCount(0);

    const look = await panel.evaluate((element) => {
      const style = getComputedStyle(element);
      return {
        background: style.backgroundColor,
        options: [...element.querySelectorAll<HTMLElement>('[role="option"]')].map((option) => ({
          text: option.textContent?.trim() ?? '',
          color: getComputedStyle(option.querySelector('.mdc-list-item__primary-text') ?? option)
            .color,
        })),
      };
    });

    const background = parse(look.background);
    expect(background[3], 'opaque list background').toBe(1);
    for (const option of look.options) {
      expect(
        contrast(parse(option.color), background),
        `contrast of "${option.text}" (${option.color} on ${look.background})`,
      ).toBeGreaterThanOrEqual(4.5);
    }

    const results = await new AxeBuilder({ page })
      .include('.mat-mdc-select-panel')
      .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
      .analyze();
    expect(results.violations.map((v) => v.id)).toEqual([]);
  });
}
