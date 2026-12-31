import { Routes, UrlSegment } from '@angular/router';
import { administratorGuard } from './core/auth/administrator.guard';
import { authGuard } from './core/auth/auth.guard';
import { guestGuard } from './core/auth/guest.guard';
import { passwordChangeGuard } from './core/auth/password-change.guard';
import { isSetupStep } from './features/setups/steps';

// Every route except /sign-in needs a session (REQ-AU-030), including not-found, so an
// unknown URL opened while signed out shows sign-in first. Every route except /sign-in and
// the change-password page also sends a user who must change the password there
// (REQ-AD-085); app.routes.spec.ts checks both for every route.
const signedIn = [authGuard, passwordChangeGuard];

export const routes: Routes = [
  {
    // REQ-AU-035: a signed-in user is sent to the start page instead.
    path: 'sign-in',
    title: 'Sign in · FEBio Web Platform',
    canActivate: [guestGuard],
    loadComponent: () => import('./pages/sign-in/sign-in').then((m) => m.SignIn),
  },
  {
    // REQ-AU-037; also the only page of a user who must change the password (REQ-AD-085).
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
    canActivate: signedIn,
    loadComponent: () => import('./features/setups/setup-list/setup-list').then((m) => m.SetupList),
  },
  { path: 'setups/:setupId', pathMatch: 'full', redirectTo: 'setups/:setupId/geometry' },
  {
    // An unknown step falls through to the not-found view (REQ-SI-094).
    path: 'setups/:setupId/:step',
    title: 'Setup · FEBio Web Platform',
    canMatch: [(_route: unknown, segments: UrlSegment[]) => isSetupStep(segments[2]?.path)],
    canActivate: signedIn,
    loadComponent: () =>
      import('./features/setups/setup-workspace/setup-workspace').then((m) => m.SetupWorkspace),
  },
  {
    path: 'materials',
    title: 'Materials · FEBio Web Platform',
    canActivate: signedIn,
    loadComponent: () =>
      import('./features/materials/material-library').then((m) => m.MaterialLibrary),
  },
  {
    // Spec 011: groups and what is shared with them (REQ-GR-077, REQ-GR-078).
    path: 'groups',
    title: 'Groups · FEBio Web Platform',
    canActivate: signedIn,
    loadComponent: () => import('./features/groups/group-list').then((m) => m.GroupList),
  },
  {
    path: 'groups/:groupId',
    title: 'Group · FEBio Web Platform',
    canActivate: signedIn,
    loadComponent: () => import('./features/groups/group-page').then((m) => m.GroupPage),
  },
  {
    // Spec 013: only an administrator gets the screen (REQ-AD-080); its four parts have their
    // own addresses (REQ-AD-081). "Groups" comes with PR 3.
    path: 'administration',
    canMatch: [administratorGuard],
    canActivate: signedIn,
    loadComponent: () =>
      import('./features/administration/administration').then((m) => m.Administration),
    children: [
      { path: '', pathMatch: 'full', redirectTo: 'accounts' },
      {
        path: 'accounts',
        title: 'Accounts · Administration · FEBio Web Platform',
        loadComponent: () =>
          import('./features/administration/accounts/accounts').then((m) => m.Accounts),
      },
      {
        path: 'ownership',
        title: 'Ownership · Administration · FEBio Web Platform',
        loadComponent: () =>
          import('./features/administration/ownership/ownership').then((m) => m.Ownership),
      },
      {
        path: 'groups',
        title: 'Groups · Administration · FEBio Web Platform',
        data: { heading: 'Groups', note: 'Groups come with a later step of this feature.' },
        loadComponent: () =>
          import('./features/administration/coming-later').then((m) => m.ComingLater),
      },
      {
        path: 'record',
        title: 'Record · Administration · FEBio Web Platform',
        loadComponent: () =>
          import('./features/administration/record/record').then((m) => m.AdministrationRecord),
      },
      {
        path: '**',
        title: 'Page not found · FEBio Web Platform',
        loadComponent: () => import('./pages/not-found/not-found').then((m) => m.NotFound),
      },
    ],
  },
  {
    // For everyone else the addresses of the screen show "Page not available" (REQ-AD-080).
    path: 'administration',
    canActivate: signedIn,
    children: [
      {
        path: '**',
        title: 'Page not available · FEBio Web Platform',
        data: { notAvailable: true },
        loadComponent: () => import('./pages/not-found/not-found').then((m) => m.NotFound),
      },
    ],
  },
  {
    // TEMPORARY: theme demo from spec 002, kept for the design checks.
    path: 'theme-demo',
    title: 'Theme demo · FEBio Web Platform',
    canActivate: signedIn,
    loadComponent: () => import('./pages/theme-demo/theme-demo').then((m) => m.ThemeDemo),
  },
  {
    // REQ-FE-010: unknown URLs show the app's own not-found view.
    path: '**',
    title: 'Page not found · FEBio Web Platform',
    canActivate: signedIn,
    loadComponent: () => import('./pages/not-found/not-found').then((m) => m.NotFound),
  },
];
