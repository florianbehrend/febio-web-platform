import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { ActivatedRoute } from '@angular/router';

/** What a part that is not built yet shows; the route says which part (`data`). */
export interface ComingLaterData {
  heading: string;
  note: string;
}

/**
 * Stands in for the parts "Ownership" and "Groups", which come with the second and third
 * pull request of spec 013 (REQ-AD-086, REQ-AD-087). Their addresses exist already
 * (REQ-AD-081).
 */
@Component({
  selector: 'app-coming-later',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <h2>{{ data.heading }}</h2>
    <p>{{ data.note }}</p>
  `,
  styles: `
    h2 {
      margin: 0 0 var(--app-space-2);
      font: var(--mat-sys-title-large);
    }

    p {
      margin: 0;
      color: var(--mat-sys-on-surface-variant);
    }
  `,
})
export class ComingLater {
  protected readonly data = inject(ActivatedRoute).snapshot.data as ComingLaterData;
}
