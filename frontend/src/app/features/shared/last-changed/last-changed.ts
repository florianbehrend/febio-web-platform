import { NgTemplateOutlet } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  LOCALE_ID,
  computed,
  inject,
  input,
  output,
} from '@angular/core';
import { changeTime } from './change-time';

/** Who changed a setup or material last, and when (REQ-GR-074). */
@Component({
  selector: 'app-last-changed',
  imports: [NgTemplateOutlet],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <ng-template #line>
      @if (by(); as name) {
        Last changed by {{ name }}, <time [attr.datetime]="at()">{{ time() }}</time>
      } @else {
        Last changed: unknown
      }
    </ng-template>
    @if (link()) {
      <button type="button" title="Show the history" (click)="history.emit()">
        <ng-container [ngTemplateOutlet]="line" />
      </button>
    } @else {
      <ng-container [ngTemplateOutlet]="line" />
    }
  `,
  styles: `
    :host {
      display: block;
      color: var(--mat-sys-on-surface-variant);
      font: var(--mat-sys-body-small);
    }

    button {
      padding: var(--app-space-1) 0;
      border: 0;
      background: none;
      color: inherit;
      font: inherit;
      text-align: start;
      text-decoration: underline;
      text-underline-offset: 2px;
      cursor: pointer;
    }

    button:hover {
      color: var(--mat-sys-primary);
    }

    button:focus-visible {
      outline: 2px solid var(--mat-sys-primary);
      outline-offset: 2px;
    }
  `,
})
export class LastChanged {
  private readonly locale = inject(LOCALE_ID);
  /** Display name of the account of the last change; null when it is not known. */
  readonly by = input.required<string | null>();
  readonly at = input.required<string>();
  /** The line is a button that asks for the history of the item (REQ-CH-070). */
  readonly link = input(false);
  readonly history = output<void>();
  protected readonly time = computed(() => changeTime(this.at(), this.locale));
}
