import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { AuthService } from './auth.service';
import { SIGN_IN_URL } from './return-url';

/**
 * On every route except `/sign-in` (contracts/ui-screens.md). A signed-out user is sent to
 * the sign-in screen, which remembers the requested URL (REQ-AU-030). Other API errors let
 * the route load, so the page can show its own error.
 */
export const authGuard: CanActivateFn = async (_route, state) => {
  const auth = inject(AuthService);
  const router = inject(Router);
  if (auth.account()) {
    return true;
  }
  try {
    if (await auth.loadSession()) {
      return true;
    }
  } catch {
    return true;
  }
  return router.createUrlTree([SIGN_IN_URL], { queryParams: { returnUrl: state.url } });
};
