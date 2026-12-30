import { TestBed } from '@angular/core/testing';
import { HttpErrorResponse } from '@angular/common/http';
import { signal } from '@angular/core';
import { PartialMatchRouteSnapshot, Route } from '@angular/router';
import { administratorGuard } from './administrator.guard';
import { AuthService } from './auth.service';
import type { AccountView } from './auth.service';

const ACCOUNT: AccountView = { sign_in_name: 'carla@example.com', display_name: 'Carla Example' };

describe('administratorGuard', () => {
  const account = signal<AccountView | null>(null);
  const isAdministrator = signal(false);
  const loadSession = vi.fn<() => Promise<AccountView | null>>();

  beforeEach(() => {
    account.set(null);
    isAdministrator.set(false);
    loadSession.mockReset();
    TestBed.configureTestingModule({
      providers: [{ provide: AuthService, useValue: { account, isAdministrator, loadSession } }],
    });
  });

  function run() {
    return TestBed.runInInjectionContext(() =>
      administratorGuard({} as Route, [], {} as PartialMatchRouteSnapshot),
    );
  }

  it('REQ-AD-080: the Administration route is available only to an administrator', async () => {
    account.set(ACCOUNT);
    expect(await run()).toBe(false);

    isAdministrator.set(true);
    expect(await run()).toBe(true);
    expect(loadSession).not.toHaveBeenCalled();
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

  it('REQ-AD-080: signed out or with an API error the route does not match', async () => {
    loadSession.mockResolvedValue(null);
    expect(await run()).toBe(false);
    loadSession.mockRejectedValue(new HttpErrorResponse({ status: 503 }));
    expect(await run()).toBe(false);
  });
});
