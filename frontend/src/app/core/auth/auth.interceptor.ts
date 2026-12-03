import { HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { Router } from '@angular/router';
import { catchError, throwError } from 'rxjs';
import { SESSION_PATH } from '../api/api-client';
import { AuthService } from './auth.service';
import { SIGN_IN_URL, isSignInPage } from './return-url';

/**
 * A 401 from any request except sign-in means the session has ended: forget the account and
 * show the sign-in screen, remembering the current page (REQ-AU-032). Never retries.
 */
export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const auth = inject(AuthService);
  const router = inject(Router);
  return next(req).pipe(
    catchError((error: unknown) => {
      const isSignIn = req.method === 'POST' && req.url === SESSION_PATH;
      if (error instanceof HttpErrorResponse && error.status === 401 && !isSignIn) {
        auth.clear();
        // While a navigation runs (e.g. the guard's session check on a deep link), the
        // current page is the one being opened, not the one still shown (REQ-AU-030).
        const navigation = router.currentNavigation();
        const current =
          navigation?.finalUrl ?? navigation?.extractedUrl ?? router.parseUrl(router.url);
        // Already on (or going to) the sign-in screen: keep its returnUrl as it is.
        if (!isSignInPage(current)) {
          void router.navigate([SIGN_IN_URL], {
            queryParams: { returnUrl: router.serializeUrl(current) },
          });
        }
      }
      return throwError(() => error);
    }),
  );
};
