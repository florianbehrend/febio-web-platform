import { ChangeDetectionStrategy, Component } from '@angular/core';

/** The material library. Placeholder until user story 2 of spec 003 is built. */
@Component({
  selector: 'app-material-library',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <h1>Materials</h1>
    <p>The material library is not available yet.</p>
  `,
  styles: `
    h1 {
      margin: 0 0 var(--app-space-3);
      font: var(--mat-sys-headline-medium);
    }

    p {
      margin: 0;
      color: var(--mat-sys-on-surface-variant);
    }
  `,
})
export class MaterialLibrary {}
