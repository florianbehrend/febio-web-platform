import { inject } from '@angular/core';
import { CanMatchFn } from '@angular/router';
import { AuthService } from './auth.service';

/**
 * On the Administration routes (REQ-AD-080). For everyone who is not an administrator the
 * routes do not match, so the address shows "Page not available" (contracts/ui-screens.md)
 * and no code of the screens is loaded. It only chooses what is shown: the backend refuses
 * every `/admin` operation on its own (REQ-AD-007).
 */
export const administratorGuard: CanMatchFn = async () => {
  const auth = inject(AuthService);
  if (!auth.account()) {
    try {
      await auth.loadSession();
    } catch {
      return false;
    }
  }
  return auth.isAdministrator();
};
