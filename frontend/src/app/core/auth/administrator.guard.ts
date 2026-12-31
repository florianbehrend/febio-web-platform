import { inject } from '@angular/core';
import { CanMatchFn, Router } from '@angular/router';
import { AuthService } from './auth.service';

/**
 * On the Administration routes (REQ-AD-080). For everyone who is not an administrator the
 * routes do not match, so the address shows "Page not available" (contracts/ui-screens.md)
 * and no code of the screens is loaded. It only chooses what is shown: the backend refuses
 * every `/admin` operation on its own (REQ-AD-007).
 *
 * The session is read each time, so a role given during the session counts at once
 * (REQ-AD-006); concurrent reads share one request. If it cannot be read (network error,
 * 5xx), the route opens and the backend's 403 decides, so an administrator is not shown
 * "Page not available" for a passing failure. A role taken back since the last read is
 * explained on the start page, as for a refused request (REQ-AD-088).
 */
export const administratorGuard: CanMatchFn = async () => {
  const auth = inject(AuthService);
  const router = inject(Router);
  const wasAdministrator = auth.isAdministrator();
  try {
    await auth.loadSession();
  } catch {
    return true;
  }
  if (wasAdministrator && !auth.isAdministrator()) {
    auth.administratorRoleTakenBack();
    return router.parseUrl('/');
  }
  return auth.isAdministrator();
};
