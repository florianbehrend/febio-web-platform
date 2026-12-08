import { defineConfig, devices } from '@playwright/test';

const PORT = 4300;

/** E2E + accessibility tests against the production build (quickstart #6). */
export default defineConfig({
  testDir: './e2e',
  fullyParallel: true,
  forbidOnly: !!process.env['CI'],
  retries: process.env['CI'] ? 1 : 0,
  // CI also writes playwright-report/, which the workflow uploads when e2e fails.
  reporter: process.env['CI'] ? [['line'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: `http://localhost:${PORT}`,
    trace: 'retain-on-failure',
  },
  projects: [
    { name: 'chromium', use: { ...devices['Desktop Chrome'] } },
    {
      name: 'firefox',
      use: {
        ...devices['Desktop Firefox'],
        // Headless Firefox creates no WebGL context, so the 3D preview never loads (#65,
        // https://bugzilla.mozilla.org/show_bug.cgi?id=1375585). CI sets
        // PLAYWRIGHT_FIREFOX_HEADED and runs under xvfb-run; without a GPU, Firefox
        // blocklists the software renderer unless WebGL is forced on.
        headless: !process.env['PLAYWRIGHT_FIREFOX_HEADED'],
        launchOptions: { firefoxUserPrefs: { 'webgl.force-enabled': true } },
      },
    },
    // Stands in for Safari, one of the supported browsers (spec 002, #64, #65).
    { name: 'webkit', use: { ...devices['Desktop Safari'] } },
  ],
  webServer: {
    command: 'npm run build && node scripts/serve-dist.mjs',
    env: { PORT: String(PORT) },
    url: `http://localhost:${PORT}`,
    reuseExistingServer: !process.env['CI'],
    timeout: 180_000,
  },
});
