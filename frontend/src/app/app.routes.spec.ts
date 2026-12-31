import { Route } from '@angular/router';
import { routes } from './app.routes';
import { administratorGuard } from './core/auth/administrator.guard';
import { authGuard } from './core/auth/auth.guard';
import { passwordChangeGuard } from './core/auth/password-change.guard';

/** The routes that show a page (a redirect is checked at its target). */
function pages(list: Route[]): Route[] {
  return list.filter((route) => route.redirectTo === undefined);
}

function byPath(path: string): Route[] {
  return routes.filter((route) => route.path === path);
}

describe('routes', () => {
  it('REQ-AU-030, REQ-AD-085: every page except sign-in needs a session, and every page except sign-in and change-password sends a user who must change the password away', () => {
    for (const route of pages(routes)) {
      const guards = route.canActivate ?? [];
      if (route.path === 'sign-in') {
        expect(guards).not.toContain(authGuard);
        expect(guards).not.toContain(passwordChangeGuard);
      } else if (route.path === 'account/password') {
        expect(guards).toEqual([authGuard]);
      } else {
        expect(guards, route.path).toEqual([authGuard, passwordChangeGuard]);
      }
    }
  });

  it('REQ-AD-081: Administration has four parts with their own addresses and opens "Accounts"', () => {
    const [administration] = byPath('administration');
    expect(administration.canMatch).toEqual([administratorGuard]);
    const children = administration.children ?? [];
    expect(children[0]).toMatchObject({ path: '', pathMatch: 'full', redirectTo: 'accounts' });
    expect(pages(children).map((route) => route.path)).toEqual([
      'accounts',
      'ownership',
      'groups',
      'record',
      '**',
    ]);
  });

  it('REQ-AD-080: for everyone else every address of the screen shows "Page not available"', () => {
    const [guarded, fallback] = byPath('administration');
    expect(routes.indexOf(fallback)).toBeGreaterThan(routes.indexOf(guarded));
    expect(fallback.canMatch).toBeUndefined();
    expect(fallback.children).toMatchObject([{ path: '**', data: { notAvailable: true } }]);
  });
});
