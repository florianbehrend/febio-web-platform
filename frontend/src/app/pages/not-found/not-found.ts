import { ChangeDetectionStrategy, Component } from '@angular/core';
import { RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';

/** Shown for unknown routes (REQ-FE-010). */
@Component({
  selector: 'app-not-found',
  imports: [RouterLink, MatButtonModule, MatIconModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <section class="not-found">
      <mat-icon class="icon" aria-hidden="true">travel_explore</mat-icon>
      <h1>Page not found</h1>
      <p>The address you opened does not exist in the FEBio Web Platform.</p>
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
export class NotFound {}
