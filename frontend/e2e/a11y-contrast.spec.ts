import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import { presetPreference, shownTheme, stubSignedIn } from './helpers';

const routes = ['/theme-demo', '/does/not/exist'];
const themes = ['light', 'dark'] as const;

test.beforeEach(async ({ page }) => {
  await stubSignedIn(page);
});

for (const theme of themes) {
  for (const route of routes) {
    test(`REQ-FE-011: WCAG 2.1 AA, zero violations on ${route} in ${theme} theme`, async ({
      page,
    }) => {
      await presetPreference(page, theme);
      await page.goto(route);
      await page.waitForLoadState('networkidle');
      expect(await shownTheme(page)).toBe(theme);

      const results = await new AxeBuilder({ page })
        .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
        .analyze();

      const summary = results.violations.map((v) => ({
        rule: v.id,
        nodes: v.nodes.map((n) => n.target.join(' ')),
      }));
      expect(summary).toEqual([]);
    });
  }
}
