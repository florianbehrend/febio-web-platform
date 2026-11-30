import { Routes } from '@angular/router';

export const routes: Routes = [
  {
    // TEMPORARY: theme demo until real pages are specified.
    path: '',
    title: 'FEBio Web Platform',
    loadComponent: () => import('./pages/theme-demo/theme-demo').then((m) => m.ThemeDemo),
  },
  {
    // REQ-FE-010: unknown URLs show the app's own not-found view.
    path: '**',
    title: 'Page not found · FEBio Web Platform',
    loadComponent: () => import('./pages/not-found/not-found').then((m) => m.NotFound),
  },
];
