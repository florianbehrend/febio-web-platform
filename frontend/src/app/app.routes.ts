import { Routes, UrlSegment } from '@angular/router';
import { authGuard } from './core/auth/auth.guard';
import { guestGuard } from './core/auth/guest.guard';
import { isSetupStep } from './features/setups/steps';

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
  // Spec 003 contracts/ui-screens.md: the start page is the setup list.
  { path: '', pathMatch: 'full', redirectTo: 'setups' },
  {
    path: 'setups',
    title: 'Setups · FEBio Web Platform',
    canActivate: [authGuard],
    loadComponent: () => import('./features/setups/setup-list/setup-list').then((m) => m.SetupList),
  },
  { path: 'setups/:setupId', pathMatch: 'full', redirectTo: 'setups/:setupId/geometry' },
  {
    // An unknown step falls through to the not-found view (REQ-SI-094).
    path: 'setups/:setupId/:step',
    title: 'Setup · FEBio Web Platform',
    canMatch: [(_route: unknown, segments: UrlSegment[]) => isSetupStep(segments[2]?.path)],
    canActivate: [authGuard],
    loadComponent: () =>
      import('./features/setups/setup-workspace/setup-workspace').then((m) => m.SetupWorkspace),
  },
  {
    path: 'materials',
    title: 'Materials · FEBio Web Platform',
    canActivate: [authGuard],
    loadComponent: () =>
      import('./features/materials/material-library').then((m) => m.MaterialLibrary),
  },
  {
    // TEMPORARY: theme demo from spec 002, kept for the design checks.
    path: 'theme-demo',
    title: 'Theme demo · FEBio Web Platform',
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
