import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { signal } from '@angular/core';
import { Router, provideRouter } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { routes } from '../../app.routes';
import { AuthService } from '../../core/auth/auth.service';
import type { AccountView } from '../../core/auth/auth.service';
import { CARLA } from './testing/administration-fixtures';

/** The Administration screen behind the routes and guards of the app. */
describe('Administration screen', () => {
  const account = signal<AccountView | null>(null);
  const isAdministrator = signal(false);
  const mustChangePassword = signal(false);
  let harness: RouterTestingHarness;
  let http: HttpTestingController;
  let router: Router;

  beforeEach(async () => {
    account.set({ sign_in_name: CARLA.sign_in_name, display_name: CARLA.display_name });
    isAdministrator.set(true);
    mustChangePassword.set(false);
    TestBed.configureTestingModule({
      providers: [
        provideRouter(routes),
        provideHttpClient(),
        provideHttpClientTesting(),
        {
          provide: AuthService,
          useValue: { account, isAdministrator, mustChangePassword, loadSession: vi.fn() },
        },
      ],
    });
    http = TestBed.inject(HttpTestingController);
    router = TestBed.inject(Router);
    harness = await RouterTestingHarness.create();
  });

  afterEach(() => http.verify());

  function el(): HTMLElement {
    return harness.routeNativeElement as HTMLElement;
  }

  function text(selector: string): string {
    return (el().querySelector(selector)?.textContent ?? '').replace(/\s+/g, ' ').trim();
  }

  async function open(url: string) {
    await harness.navigateByUrl(url);
    await harness.fixture.whenStable();
  }

  it('REQ-AD-081: the screen has four parts, each with its own address, and opens "Accounts"', async () => {
    await open('/administration');
    expect(router.url).toBe('/administration/accounts');
    http.expectOne('/api/v1/admin/accounts').flush([CARLA]);
    expect(text('h1')).toBe('Administration');

    const links = [...el().querySelectorAll('nav[aria-label="Administration"] a')];
    expect(links.map((a) => [a.textContent?.trim(), a.getAttribute('href')])).toEqual([
      ['Accounts', '/administration/accounts'],
      ['Ownership', '/administration/ownership'],
      ['Groups', '/administration/groups'],
      ['Record', '/administration/record'],
    ]);
    // The open part is marked for assistive technology, not by colour alone.
    expect(links.map((a) => a.getAttribute('aria-current'))).toEqual(['page', null, null, null]);

    await open('/administration/record');
    http.expectOne('/api/v1/admin/record').flush({ entries: [], next_cursor: null });
    await harness.fixture.whenStable();
    expect(text('.empty')).toBe('No administrator actions yet.');
    expect(
      [...el().querySelectorAll('nav[aria-label="Administration"] a')].map((a) =>
        a.getAttribute('aria-current'),
      ),
    ).toEqual([null, null, null, 'page']);
  });

  it('REQ-AD-081: "Ownership" has its address, and "Groups" says that it comes later', async () => {
    await open('/administration/ownership');
    http.expectOne('/api/v1/admin/ownership').flush({
      deactivated_owners: [],
      without_owner: { setups: 0, materials: 0 },
    });
    await harness.fixture.whenStable();
    expect([text('h2'), text('.empty')]).toEqual([
      'Items without an active owner',
      'Every item has an active owner.',
    ]);
    await open('/administration/groups');
    expect([text('h2'), text('h2 + p')]).toEqual([
      'Groups',
      'Groups come with a later step of this feature.',
    ]);
  });

  it('REQ-AD-080: for a user without the role every address of the screen shows "Page not available"', async () => {
    isAdministrator.set(false);
    for (const url of ['/administration', '/administration/accounts', '/administration/record']) {
      await open(url);
      expect(router.url).toBe(url);
      expect(text('h1')).toBe('Page not available');
    }
    // Nothing of the screen was asked from the server (afterEach verifies).
  });

  it('REQ-FE-010: an unknown address below the screen shows "Page not found" to an administrator', async () => {
    await open('/administration/nothing');
    expect(text('app-not-found h1')).toBe('Page not found');
  });

  it('REQ-AD-085: an administrator who must change the password gets the change-password page instead', async () => {
    mustChangePassword.set(true);
    await open('/administration/record');
    expect(router.url).toBe('/account/password?returnUrl=%2Fadministration%2Frecord');
    expect(text('[data-must-change]')).toBe(
      'Your password was set by an administrator. Choose your own password to continue.',
    );
  });
});
