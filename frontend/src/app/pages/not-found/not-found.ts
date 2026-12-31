import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';

/**
 * Shown for unknown routes (REQ-FE-010). With the route data `notAvailable` it stands for a
 * page that exists but is not for this user: the Administration screen for everyone who is
 * not an administrator (REQ-AD-080).
 */
@Component({
  selector: 'app-not-found',
  imports: [RouterLink, MatButtonModule, MatIconModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <section class="not-found">
      <mat-icon class="icon" aria-hidden="true">travel_explore</mat-icon>
      @if (notAvailable) {
        <h1>Page not available</h1>
        <p>This page is not available to your account.</p>
      } @else {
        <h1>Page not found</h1>
        <p>The address you opened does not exist in the FEBio Web Platform.</p>
      }
      <a mat-flat-button routerLink="/">Back to start</a>
    </section>
  `,
  styles: `
    .not-found {
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: var(--app-space-3);
      padding: var(--app-space-8) var(--app-space-5);
      border: 1px solid var(--app-card-line);
      border-radius: var(--mat-sys-corner-medium);
      background-color: var(--app-card);
      box-shadow: var(--app-card-shadow);
      text-align: center;
    }

    .icon {
      width: 48px;
      height: 48px;
      font-size: 48px;
      color: var(--mat-sys-on-surface-variant);
    }

    h1 {
      margin: 0;
      font: var(--mat-sys-headline-medium);
    }

    p {
      margin: 0;
      color: var(--mat-sys-on-surface-variant);
    }
  `,
})
export class NotFound {
  protected readonly notAvailable = inject(ActivatedRoute).snapshot.data['notAvailable'] === true;
}
