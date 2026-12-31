import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { AuthService } from './auth.service';
import { CHANGE_PASSWORD_URL } from './return-url';

/**
 * On every route except `/sign-in` and the change-password page itself. While the account
 * must change its password, every address shows the change-password page, which remembers
 * the requested URL (REQ-AD-085). A signed-out user is left to `authGuard`.
 */
export const passwordChangeGuard: CanActivateFn = async (_route, state) => {
  const auth = inject(AuthService);
  const router = inject(Router);
  if (!auth.account()) {
    try {
      await auth.loadSession();
    } catch {
      return true;
    }
  }
  return auth.mustChangePassword()
    ? router.createUrlTree([CHANGE_PASSWORD_URL], { queryParams: { returnUrl: state.url } })
    : true;
};
