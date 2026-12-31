import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  LOCALE_ID,
  afterNextRender,
  computed,
  inject,
  input,
  output,
  viewChild,
} from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import type { StaleVersion } from '../../../core/api/problem';
import { staleVersionText } from './stale-version-text';

/**
 * Shown at the place of a change that was refused because the item was changed in the meantime
 * (REQ-GR-075). What the user typed stays, so they can copy it; "Show what changed" keeps it as
 * well (REQ-CH-074), the other action discards it and shows the item as it is now. Takes the
 * focus when it appears.
 */
@Component({
  selector: 'app-stale-version-banner',
  imports: [MatButtonModule, MatIconModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="banner" role="alert" tabindex="-1" #banner>
      <mat-icon aria-hidden="true">sync_problem</mat-icon>
      <p>{{ text() }}</p>
      <button mat-flat-button type="button" (click)="discard.emit()">
        Discard my changes and reload
      </button>
      @if (historyOffered()) {
        <button mat-stroked-button type="button" class="show" (click)="showChanges.emit()">
          Show what changed
        </button>
      }
      @if (error()) {
        <p class="error">{{ error() }}</p>
      }
    </div>
  `,
  styles: `
    .banner {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: var(--app-space-2) var(--app-space-3);
      padding: var(--app-space-3) var(--app-space-4);
      border-radius: var(--mat-sys-corner-medium);
      background: var(--mat-sys-error-container);
      color: var(--mat-sys-on-error-container);
    }

    p {
      flex: 1 1 32ch;
      margin: 0;
    }

    .show {
      --mat-button-outlined-label-text-color: currentcolor;
      --mat-button-outlined-outline-color: currentcolor;
    }

    .error {
      flex-basis: 100%;
    }
  `,
})
export class StaleVersionBanner {
  private readonly locale = inject(LOCALE_ID);
  private readonly banner = viewChild.required<ElementRef<HTMLElement>>('banner');

  readonly item = input.required<'setup' | 'material'>();
  readonly stale = input.required<StaleVersion>();
  /** Why the item could not be read again. */
  readonly error = input('');
  /** The user gives up what they typed and wants to see the item as it is now. */
  readonly discard = output<void>();
  /** The user wants to see what was changed in the meantime (REQ-CH-074). */
  readonly showChanges = output<void>();

  /** Materials have no history yet (spec 014, issue #176). */
  protected readonly historyOffered = computed(
    () => this.item() === 'setup' && this.stale().changes_since > 0,
  );
  protected readonly text = computed(() =>
    staleVersionText(this.item(), this.stale(), this.locale),
  );

  constructor() {
    afterNextRender(() => this.banner().nativeElement.focus());
  }
}
