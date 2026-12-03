import { ChangeDetectionStrategy, Component, input } from '@angular/core';

/** Stands in for a step of the setup whose screen is not built yet. */
@Component({
  selector: 'app-step-placeholder',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <h2>{{ title() }}</h2>
    <p>This step is not available yet.</p>
  `,
  styles: `
    h2 {
      margin: 0 0 var(--app-space-3);
      font: var(--mat-sys-title-large);
    }

    p {
      margin: 0;
      color: var(--mat-sys-on-surface-variant);
    }
  `,
})
export class StepPlaceholder {
  readonly title = input.required<string>();
}
