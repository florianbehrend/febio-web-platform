import { ChangeDetectionStrategy, Component } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';

/** The parts of the Administration screen, each with its own address (REQ-AD-081). */
export const ADMINISTRATION_PARTS = [
  { path: 'accounts', label: 'Accounts' },
  { path: 'ownership', label: 'Ownership' },
  { path: 'groups', label: 'Groups' },
  { path: 'record', label: 'Record' },
] as const;

/**
 * The Administration screen (spec 013): its heading, the links to its parts and the part
 * that is open. Only an administrator gets here (`administratorGuard`, REQ-AD-080).
 */
@Component({
  selector: 'app-administration',
  imports: [RouterLink, RouterLinkActive, RouterOutlet],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <section class="administration">
      <h1>Administration</h1>
      <nav aria-label="Administration" class="parts">
        <ul>
          @for (part of parts; track part.path) {
            <li>
              <a [routerLink]="part.path" routerLinkActive="current" ariaCurrentWhenActive="page">{{
                part.label
              }}</a>
            </li>
          }
        </ul>
      </nav>
      <router-outlet />
    </section>
  `,
  styleUrl: './administration.scss',
})
export class Administration {
  protected readonly parts = ADMINISTRATION_PARTS;
}
