import {
  ChangeDetectionStrategy,
  Component,
  LOCALE_ID,
  computed,
  inject,
  input,
} from '@angular/core';
import { changeTime } from './change-time';

/** Who changed a setup or material last, and when (REQ-GR-074). */
@Component({
  selector: 'app-last-changed',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @if (by(); as name) {
      Last changed by {{ name }}, <time [attr.datetime]="at()">{{ time() }}</time>
    } @else {
      Last changed: unknown
    }
  `,
  styles: `
    :host {
      display: block;
      color: var(--mat-sys-on-surface-variant);
      font: var(--mat-sys-body-small);
    }
  `,
})
export class LastChanged {
  private readonly locale = inject(LOCALE_ID);
  /** Display name of the account of the last change; null when it is not known. */
  readonly by = input.required<string | null>();
  readonly at = input.required<string>();
  protected readonly time = computed(() => changeTime(this.at(), this.locale));
}
