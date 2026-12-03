import { Routes } from '@angular/router';
import { authGuard } from './core/auth/auth.guard';
import { guestGuard } from './core/auth/guest.guard';

// Every route except /sign-in needs a session (REQ-AU-030), including not-found, so an
// unknown URL opened while signed out shows sign-in first.
export const routes: Routes = [
  {
    // REQ-AU-035: a signed-in user is sent to the start page instead.
    path: 'sign-in',
    title: 'Sign in · FEBio Web Platform',
    canActivate: [guestGuard],
    loadComponent: () => import('./pages/sign-in/sign-in').then((m) => m.SignIn),
  },
  {
    // REQ-AU-037
    path: 'account/password',
    title: 'Change password · FEBio Web Platform',
    canActivate: [authGuard],
    loadComponent: () =>
      import('./pages/change-password/change-password').then((m) => m.ChangePassword),
  },
  {
    // TEMPORARY: theme demo until real pages are specified.
    path: '',
    title: 'FEBio Web Platform',
    canActivate: [authGuard],
    loadComponent: () => import('./pages/theme-demo/theme-demo').then((m) => m.ThemeDemo),
  },
  {
    // REQ-FE-010: unknown URLs show the app's own not-found view.
    path: '**',
    title: 'Page not found · FEBio Web Platform',
    canActivate: [authGuard],
    loadComponent: () => import('./pages/not-found/not-found').then((m) => m.NotFound),
  },
];
