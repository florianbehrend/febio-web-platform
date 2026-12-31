import { HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { Router, UrlTree } from '@angular/router';
import { catchError, throwError } from 'rxjs';
import { SESSION_PATH, isAdminPath } from '../api/api-client';
import { AuthService } from './auth.service';
import { CHANGE_PASSWORD_URL, SIGN_IN_URL, isChangePasswordPage, isSignInPage } from './return-url';

/** The `code` of the 403 answered while the account must change its password (REQ-AD-021). */
export const PASSWORD_CHANGE_REQUIRED = 'password_change_required';
/** The code of the 403 for a user without the administrator role (REQ-AD-007). */
export const NOT_ADMINISTRATOR = 'not_administrator';

/**
 * What an answer says about the session, in one place for the whole app. Never retries.
 *
 * - 401 from any request except sign-in: the session has ended. Forget the account and show
 *   the sign-in screen, remembering the current page (REQ-AU-032).
 * - 403 with the code `password_change_required`: show the change-password page, remembering
 *   the current page (REQ-AD-085).
 * - Any other 403 from an Administration request: the role was taken back. Say so and show
 *   the start page (REQ-AD-088).
 *
 * The error still reaches the caller.
 */
export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const auth = inject(AuthService);
  const router = inject(Router);

  // While a navigation runs (e.g. the guard's session check on a deep link), the current
  // page is the one being opened, not the one still shown (REQ-AU-030).
  const currentPage = (): UrlTree => {
    const navigation = router.currentNavigation();
    return navigation?.finalUrl ?? navigation?.extractedUrl ?? router.parseUrl(router.url);
  };

  return next(req).pipe(
    catchError((error: unknown) => {
      const isSignIn = req.method === 'POST' && req.url === SESSION_PATH;
      if (error instanceof HttpErrorResponse && error.status === 401 && !isSignIn) {
        auth.clear();
        const current = currentPage();
        // Already on (or going to) the sign-in screen: keep its returnUrl as it is.
        if (!isSignInPage(current)) {
          void router.navigate([SIGN_IN_URL], {
            queryParams: { returnUrl: router.serializeUrl(current) },
          });
        }
      } else if (error instanceof HttpErrorResponse && error.status === 403) {
        if (problemCode(error) === PASSWORD_CHANGE_REQUIRED) {
          auth.passwordChangeRequired();
          const current = currentPage();
          if (!isChangePasswordPage(current)) {
            void router.navigate([CHANGE_PASSWORD_URL], {
              queryParams: { returnUrl: router.serializeUrl(current) },
            });
          }
        } else if (isAdminPath(req.url) && problemCode(error) === NOT_ADMINISTRATOR) {
          // Only this 403 means the role is gone; others, such as a refused cross-site
          // request (REQ-AU-014), stay with the screen that asked.
          auth.administratorRoleTakenBack();
          void router.navigate(['/']);
        }
      }
      return throwError(() => error);
    }),
  );
};

/** The extension member `code` of a Problem Details answer, if it has one. */
function problemCode(error: HttpErrorResponse): string | null {
  const body = error.error as { code?: unknown } | null;
  return typeof body?.code === 'string' ? body.code : null;
}
