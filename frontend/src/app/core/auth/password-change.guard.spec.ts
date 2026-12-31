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
import { AuthService } from './auth.service';
import type { AccountView } from './auth.service';
import { passwordChangeGuard } from './password-change.guard';

const ACCOUNT: AccountView = { sign_in_name: 'dan@example.com', display_name: 'Dan Example' };

describe('passwordChangeGuard', () => {
  const account = signal<AccountView | null>(null);
  const mustChangePassword = signal(false);
  const loadSession = vi.fn<() => Promise<AccountView | null>>();

  beforeEach(() => {
    account.set(null);
    mustChangePassword.set(false);
    loadSession.mockReset();
    TestBed.configureTestingModule({
      providers: [
        provideRouter([]),
        { provide: AuthService, useValue: { account, mustChangePassword, loadSession } },
      ],
    });
  });

  function run(url: string) {
    return TestBed.runInInjectionContext(() =>
      passwordChangeGuard({} as ActivatedRouteSnapshot, { url } as RouterStateSnapshot),
    );
  }

  it('REQ-AD-085: a user who must change the password sees only the change-password page', async () => {
    account.set(ACCOUNT);
    mustChangePassword.set(true);
    for (const [url, target] of [
      ['/setups/42/loads?tab=a', '/account/password?returnUrl=%2Fsetups%2F42%2Floads%3Ftab%3Da'],
      ['/materials', '/account/password?returnUrl=%2Fmaterials'],
      ['/administration/accounts', '/account/password?returnUrl=%2Fadministration%2Faccounts'],
    ]) {
      const result = await run(url);
      expect(result).toBeInstanceOf(UrlTree);
      expect(TestBed.inject(Router).serializeUrl(result as UrlTree)).toBe(target);
    }
    expect(loadSession).not.toHaveBeenCalled();
  });

  it('REQ-AD-085: every other user passes', async () => {
    account.set(ACCOUNT);
    expect(await run('/setups')).toBe(true);
  });

  it('REQ-AD-085: on a direct link the session is read first', async () => {
    loadSession.mockImplementation(() => {
      account.set(ACCOUNT);
      mustChangePassword.set(true);
      return Promise.resolve(ACCOUNT);
    });
    const result = await run('/setups');
    expect(TestBed.inject(Router).serializeUrl(result as UrlTree)).toBe(
      '/account/password?returnUrl=%2Fsetups',
    );
  });

  it('REQ-AD-085: signed out or with an API error the sign-in guard decides', async () => {
    loadSession.mockResolvedValue(null);
    expect(await run('/setups')).toBe(true);
    loadSession.mockRejectedValue(new HttpErrorResponse({ status: 503 }));
    expect(await run('/setups')).toBe(true);
  });
});
