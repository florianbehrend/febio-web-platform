import { TestBed } from '@angular/core/testing';
import { HttpErrorResponse } from '@angular/common/http';
import { signal } from '@angular/core';
import {
  ActivatedRouteSnapshot,
  Router,
  RouterStateSnapshot,
  UrlTree,
  provideRouter,
} from '@angular/router';
import { authGuard } from './auth.guard';
import { AuthService } from './auth.service';
import type { AccountView } from './auth.service';

const ACCOUNT: AccountView = { sign_in_name: 'anna@example.com', display_name: 'Anna Example' };

describe('authGuard', () => {
  const account = signal<AccountView | null>(null);
  const loadSession = vi.fn<() => Promise<AccountView | null>>();

  beforeEach(() => {
    account.set(null);
    loadSession.mockReset();
    TestBed.configureTestingModule({
      providers: [provideRouter([]), { provide: AuthService, useValue: { account, loadSession } }],
    });
  });

  function run(url: string) {
    return TestBed.runInInjectionContext(() =>
      authGuard({} as ActivatedRouteSnapshot, { url } as RouterStateSnapshot),
    );
  }

  it('REQ-AU-030: signed-out user is redirected to /sign-in with returnUrl of the requested URL', async () => {
    loadSession.mockResolvedValue(null);
    const result = await run('/projects/42?tab=a');
    expect(result).toBeInstanceOf(UrlTree);
    expect(TestBed.inject(Router).serializeUrl(result as UrlTree)).toBe(
      '/sign-in?returnUrl=%2Fprojects%2F42%3Ftab%3Da',
    );
  });

  it('REQ-AU-030: signed-in user passes', async () => {
    loadSession.mockResolvedValue(ACCOUNT);
    expect(await run('/')).toBe(true);
  });

  it('REQ-AU-030: a known account passes without calling the API', async () => {
    account.set(ACCOUNT);
    expect(await run('/')).toBe(true);
    expect(loadSession).not.toHaveBeenCalled();
  });

  it('REQ-AU-030: other API errors let the route load', async () => {
    loadSession.mockRejectedValue(new HttpErrorResponse({ status: 503 }));
    expect(await run('/')).toBe(true);
  });
});
