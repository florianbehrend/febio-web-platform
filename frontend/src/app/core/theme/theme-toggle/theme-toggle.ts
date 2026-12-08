import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { MatButtonToggleChange, MatButtonToggleModule } from '@angular/material/button-toggle';
import { MatIconModule } from '@angular/material/icon';
import { ThemeService } from '../theme.service';
import { ThemePreference } from '../theme-preference';

interface ThemeOption {
  value: ThemePreference;
  label: string;
  icon: string;
}

/** Light / Dark / System control (REQ-FE-003, REQ-FE-004). */
@Component({
  selector: 'app-theme-toggle',
  imports: [MatButtonToggleModule, MatIconModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <mat-button-toggle-group
      aria-label="Colour theme"
      hideSingleSelectionIndicator
      [value]="theme.preference()"
      (change)="select($event)"
    >
      @for (option of options; track option.value) {
        <mat-button-toggle [value]="option.value" [aria-label]="option.label">
          <mat-icon aria-hidden="true">{{ option.icon }}</mat-icon>
          <span class="label">{{ option.label }}</span>
        </mat-button-toggle>
      }
    </mat-button-toggle-group>
  `,
  styles: `
    mat-button-toggle-group {
      display: flex;
    }

    mat-button-toggle {
      flex: 1;
    }

    mat-icon {
      width: 18px;
      height: 18px;
      font-size: 18px;
      vertical-align: middle;
      margin-inline-end: var(--app-space-1);
    }

    .label {
      vertical-align: middle;
    }
  `,
})
export class ThemeToggle {
  protected readonly theme = inject(ThemeService);

  protected readonly options: readonly ThemeOption[] = [
    { value: 'light', label: 'Light', icon: 'light_mode' },
    { value: 'dark', label: 'Dark', icon: 'dark_mode' },
    { value: 'system', label: 'System', icon: 'contrast' },
  ];

  protected select(event: MatButtonToggleChange): void {
    this.theme.setPreference(event.value as ThemePreference);
  }
}
