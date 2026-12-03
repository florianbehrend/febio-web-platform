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
import { guestGuard } from './guest.guard';
import { AuthService } from './auth.service';
import type { AccountView } from './auth.service';

const ACCOUNT: AccountView = { sign_in_name: 'anna@example.com', display_name: 'Anna Example' };

describe('guestGuard', () => {
  const account = signal<AccountView | null>(null);
  const loadSession = vi.fn<() => Promise<AccountView | null>>();

  beforeEach(() => {
    account.set(null);
    loadSession.mockReset();
    TestBed.configureTestingModule({
      providers: [provideRouter([]), { provide: AuthService, useValue: { account, loadSession } }],
    });
  });

  function run() {
    return TestBed.runInInjectionContext(() =>
      guestGuard({} as ActivatedRouteSnapshot, { url: '/sign-in' } as RouterStateSnapshot),
    );
  }

  it('REQ-AU-035: signed-in user opening /sign-in is sent to /', async () => {
    loadSession.mockResolvedValue(ACCOUNT);
    const result = await run();
    expect(result).toBeInstanceOf(UrlTree);
    expect(TestBed.inject(Router).serializeUrl(result as UrlTree)).toBe('/');
  });

  it('REQ-AU-035: a known account is sent to / without calling the API', async () => {
    account.set(ACCOUNT);
    const result = await run();
    expect(TestBed.inject(Router).serializeUrl(result as UrlTree)).toBe('/');
    expect(loadSession).not.toHaveBeenCalled();
  });

  it('REQ-AU-035: signed-out user may open /sign-in', async () => {
    loadSession.mockResolvedValue(null);
    expect(await run()).toBe(true);
  });

  it('REQ-AU-035: an API error still shows the sign-in screen', async () => {
    loadSession.mockRejectedValue(new HttpErrorResponse({ status: 503 }));
    expect(await run()).toBe(true);
  });
});
