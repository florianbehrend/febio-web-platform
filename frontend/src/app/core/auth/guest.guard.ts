import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { AuthService } from './auth.service';

/** On `/sign-in`: a signed-in user is sent to the start page instead (REQ-AU-035). */
export const guestGuard: CanActivateFn = async () => {
  const auth = inject(AuthService);
  const router = inject(Router);
  let signedIn = auth.account() !== null;
  if (!signedIn) {
    try {
      signedIn = (await auth.loadSession()) !== null;
    } catch {
      signedIn = false;
    }
  }
  return signedIn ? router.createUrlTree(['/']) : true;
};
