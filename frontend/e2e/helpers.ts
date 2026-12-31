import AxeBuilder from '@axe-core/playwright';
import { Locator, Page, expect } from '@playwright/test';

export const STORAGE_KEY = 'febio.theme-preference';

export const SESSION_URL = '**/api/v1/auth/session';

export interface StubAccount {
  sign_in_name: string;
  display_name: string;
}

export const ANNA: StubAccount = { sign_in_name: 'anna@example.com', display_name: 'Anna Example' };

/** A `SessionView` body as the backend returns it. */
export function sessionBody(account: StubAccount = ANNA) {
  return {
    account,
    expires_at: new Date(Date.now() + 7 * 24 * 3600 * 1000).toISOString(),
    idle_timeout_seconds: 28800,
  };
}

/** A Problem Details response for `route.fulfill`. */
export function problem(status: number, title: string, detail?: string) {
  return {
    status,
    contentType: 'application/problem+json',
    body: JSON.stringify({ type: 'about:blank', title, status, detail }),
  };
}

/** Answers `GET /api/v1/auth/session` with 200, so guarded pages open (REQ-AU-030). */
export async function stubSignedIn(page: Page, account: StubAccount = ANNA): Promise<void> {
  await page.route(SESSION_URL, (route) =>
    route.request().method() === 'GET'
      ? route.fulfill({ json: sessionBody(account) })
      : route.fallback(),
  );
}

/** Answers `GET /api/v1/auth/session` with 401, so guarded pages show sign-in. */
export async function stubSignedOut(page: Page): Promise<void> {
  await page.route(SESSION_URL, (route) =>
    route.request().method() === 'GET'
      ? route.fulfill(problem(401, 'Not authenticated', 'Sign in to use this endpoint.'))
      : route.fallback(),
  );
}

/** Saves a theme preference before any page script runs. */
export async function presetPreference(page: Page, value: string): Promise<void> {
  await page.addInitScript(
    ([key, v]) => {
      // Only on the first load, so reload tests see what the app saved.
      if (!sessionStorage.getItem('__preset')) {
        localStorage.setItem(key, v);
        sessionStorage.setItem('__preset', '1');
      }
    },
    [STORAGE_KEY, value],
  );
}

/** Which theme is actually painted: judged by the page background luminance. */
export async function shownTheme(page: Page): Promise<'light' | 'dark'> {
  return page.evaluate(() => {
    const bg = getComputedStyle(document.body).backgroundColor;
    const probe = document.createElement('canvas').getContext('2d')!;
    probe.fillStyle = bg;
    probe.fillRect(0, 0, 1, 1);
    const [r, g, b] = probe.getImageData(0, 0, 1, 1).data;
    const luminance = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255;
    return luminance < 0.5 ? 'dark' : 'light';
  });
}

/** The open option list of a Material select (rendered in the overlay, not in the field). */
export function openPanel(page: Page): Locator {
  return page.locator('.mat-mdc-select-panel');
}

/** Open a Material select and pick the option with exactly this text. */
export async function chooseOption(select: Locator, option: string): Promise<void> {
  const page = select.page();
  await select.click();
  await openPanel(page).getByRole('option', { name: option, exact: true }).click();
  await expect(openPanel(page)).toHaveCount(0);
}

/** The option texts a Material select offers; the panel is closed again afterwards. */
export async function optionTexts(select: Locator): Promise<string[]> {
  const page = select.page();
  await select.click();
  const texts = (await openPanel(page).getByRole('option').allTextContents()).map((t) => t.trim());
  await page.keyboard.press('Escape');
  await expect(openPanel(page)).toHaveCount(0);
  return texts;
}

/**
 * The ARIA element reflection properties (`element.ariaLabelledByElements` and the like).
 * Firefox before 163 crashes its content process ("Page crashed") when one of them is read
 * in the page after Playwright's own script read it in its separate world, which every
 * `getByRole` or `getByLabel` that looks at the element does
 * (https://bugzilla.mozilla.org/show_bug.cgi?id=2090055, #70). axe-core reads them first,
 * for example in `aria-input-field-name` on the Parts list.
 */
const ARIA_ELEMENT_REFLECTION = [
  'ariaLabelledByElements',
  'ariaDescribedByElements',
  'ariaOwnsElements',
  'ariaControlsElements',
  'ariaFlowToElements',
  'ariaDetailsElements',
  'ariaErrorMessageElements',
];

/** Firefox versions before this one need `hideAriaElementReflection` (bug 2090055). */
const FIREFOX_REFLECTION_FIXED = 163;

/**
 * While axe scans a page in Firefox before 163, the reflection properties read as `null` in
 * the page, so axe uses the `aria-*` attributes instead. The app sets these relations only as
 * attributes, so every rule still runs with the same result. From Firefox 163 the workaround
 * turns itself off; delete it once Playwright's Firefox is 163 or later.
 */
async function hideAriaElementReflection(page: Page, hide: boolean): Promise<void> {
  await page.evaluate(
    ([props, hideThem]) => {
      const saved = window as unknown as { __e2eReflection?: Record<string, PropertyDescriptor> };
      if (hideThem) {
        saved.__e2eReflection = {};
        for (const prop of props) {
          const descriptor = Object.getOwnPropertyDescriptor(Element.prototype, prop);
          if (descriptor) {
            saved.__e2eReflection[prop] = descriptor;
            Object.defineProperty(Element.prototype, prop, { configurable: true, get: () => null });
          }
        }
      } else {
        for (const [prop, descriptor] of Object.entries(saved.__e2eReflection ?? {})) {
          Object.defineProperty(Element.prototype, prop, descriptor);
        }
        delete saved.__e2eReflection;
      }
    },
    [ARIA_ELEMENT_REFLECTION, hide] as const,
  );
}

/**
 * WCAG 2.1 A and AA violations of the page, as rule IDs with the elements they concern.
 * `include` limits the scan to the elements matching this selector.
 */
export async function wcagViolations(page: Page, include?: string) {
  const browser = page.context().browser();
  const hideReflection =
    browser?.browserType().name() === 'firefox' &&
    Number.parseInt(browser.version(), 10) < FIREFOX_REFLECTION_FIXED;
  const builder = new AxeBuilder({ page });
  if (include) {
    builder.include(include);
  }
  if (hideReflection) {
    await hideAriaElementReflection(page, true);
  }
  let results;
  try {
    results = await builder.withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
  } catch (error) {
    // The page may have crashed or closed: report the scan's error, not the restore's.
    if (hideReflection) {
      await hideAriaElementReflection(page, false).catch(() => undefined);
    }
    throw error;
  }
  if (hideReflection) {
    await hideAriaElementReflection(page, false);
  }
  return results.violations.map((v) => ({
    rule: v.id,
    nodes: v.nodes.map((n) => n.target.join(' ')),
  }));
}

/**
 * A menu, a dialog or a message below a field fades in; half-transparent text would be
 * measured as low contrast. An animation exists only once the page was painted with what is
 * new, so a frame goes by first. A cancelled animation rejects `finished` (seen in WebKit)
 * and is over as well.
 */
export async function violationsOnceSettled(page: Page) {
  await page.evaluate(async () => {
    await new Promise((painted) => requestAnimationFrame(() => requestAnimationFrame(painted)));
    await Promise.all(document.getAnimations().map((a) => a.finished.catch(() => undefined)));
  });
  return wcagViolations(page);
}
