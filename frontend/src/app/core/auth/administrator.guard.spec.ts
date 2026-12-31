import { TestBed } from '@angular/core/testing';
import { HttpErrorResponse } from '@angular/common/http';
import { signal } from '@angular/core';
import { PartialMatchRouteSnapshot, Route, Router, UrlTree, provideRouter } from '@angular/router';
import { administratorGuard } from './administrator.guard';
import { AuthService } from './auth.service';
import type { AccountView } from './auth.service';

const ACCOUNT: AccountView = { sign_in_name: 'carla@example.com', display_name: 'Carla Example' };

describe('administratorGuard', () => {
  const account = signal<AccountView | null>(null);
  const isAdministrator = signal(false);
  const loadSession = vi.fn<() => Promise<AccountView | null>>();
  const administratorRoleTakenBack = vi.fn();

  beforeEach(() => {
    account.set(null);
    isAdministrator.set(false);
    loadSession.mockReset();
    administratorRoleTakenBack.mockReset();
    TestBed.configureTestingModule({
      providers: [
        provideRouter([]),
        {
          provide: AuthService,
          useValue: { account, isAdministrator, loadSession, administratorRoleTakenBack },
        },
      ],
    });
  });

  function run() {
    return TestBed.runInInjectionContext(() =>
      administratorGuard({} as Route, [], {} as PartialMatchRouteSnapshot),
    );
  }

  it('REQ-AD-080: the Administration route is available only to an administrator', async () => {
    account.set(ACCOUNT);
    loadSession.mockResolvedValue(ACCOUNT);
    expect(await run()).toBe(false);

    isAdministrator.set(true);
    expect(await run()).toBe(true);
  });

  it('REQ-AD-006: a role given during the session counts when the route is opened', async () => {
    account.set(ACCOUNT); // signed in as a plain user, the app still says "no"
    loadSession.mockImplementation(() => {
      isAdministrator.set(true);
      return Promise.resolve(ACCOUNT);
    });
    expect(await run()).toBe(true);
    expect(loadSession).toHaveBeenCalledOnce();
  });

  it('REQ-AD-080: on a direct link the session is read first', async () => {
    loadSession.mockImplementation(() => {
      account.set(ACCOUNT);
      isAdministrator.set(true);
      return Promise.resolve(ACCOUNT);
    });
    expect(await run()).toBe(true);
    expect(loadSession).toHaveBeenCalledOnce();
  });

  it('REQ-AD-088: a role taken back since the last read is explained on the start page', async () => {
    account.set(ACCOUNT);
    isAdministrator.set(true);
    loadSession.mockImplementation(() => {
      isAdministrator.set(false);
      return Promise.resolve(ACCOUNT);
    });
    const result = await run();
    expect(result).toBeInstanceOf(UrlTree);
    expect(TestBed.inject(Router).serializeUrl(result as UrlTree)).toBe('/');
    expect(administratorRoleTakenBack).toHaveBeenCalledOnce();
  });

  it('REQ-AD-080: signed out the route does not match', async () => {
    loadSession.mockResolvedValue(null);
    expect(await run()).toBe(false);
  });

  it('REQ-AD-007: when the session cannot be read the route opens and the backend decides', async () => {
    loadSession.mockRejectedValue(new HttpErrorResponse({ status: 503 }));
    expect(await run()).toBe(true);
    loadSession.mockRejectedValue(new HttpErrorResponse({ status: 0 }));
    expect(await run()).toBe(true);
  });
});
