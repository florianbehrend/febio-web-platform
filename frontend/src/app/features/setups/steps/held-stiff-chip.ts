import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { MatTooltipModule } from '@angular/material/tooltip';

export const HELD_STIFF_EXPLANATION =
  'This part keeps its shape during the simulation, because it is fixed or moved as a whole.';

/**
 * Marks a part that is held stiff wherever the part is listed (REQ-SI-057). The explanation
 * is a tooltip and the description of the chip for assistive technology.
 */
@Component({
  selector: 'app-held-stiff-chip',
  imports: [MatTooltipModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<span
    class="chip"
    data-held-stiff
    [attr.tabindex]="focusable() ? 0 : null"
    [matTooltip]="explanation"
    >held stiff</span
  >`,
  styles: `
    .chip {
      display: inline-block;
      padding: 0 var(--app-space-2);
      border: 1px solid var(--mat-sys-outline);
      border-radius: var(--mat-sys-corner-full);
      color: var(--mat-sys-on-surface);
      font: var(--mat-sys-label-medium);
      white-space: nowrap;
      cursor: help;

      &:focus-visible {
        outline: 2px solid var(--mat-sys-primary);
        outline-offset: 2px;
      }
    }
  `,
})
export class HeldStiffChip {
  /** False inside another control, such as a row of the part list. */
  readonly focusable = input(true);
  protected readonly explanation = HELD_STIFF_EXPLANATION;
}
