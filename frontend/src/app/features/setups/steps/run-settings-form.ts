import {
  ChangeDetectionStrategy,
  Component,
  computed,
  input,
  linkedSignal,
  output,
} from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { parseNumber } from './vector-input';

/**
 * The three settings of a run that a user may change (REQ-RN-044). Local until the runs API
 * is part of the generated API description.
 */
export interface UserSettings {
  corner_radius_mm: number;
  contact_penalty: number;
  max_step_mm: number;
}

type Field = keyof UserSettings;

interface FieldInfo {
  name: Field;
  label: string;
  explanation: string;
  min: number;
  max: number;
  /** Empty for a value without a unit. */
  unit: string;
}

/** Wording of contracts/ui-screens.md, limits of REQ-RN-044. */
const FIELDS: FieldInfo[] = [
  {
    name: 'corner_radius_mm',
    label: 'Corner rounding radius (mm)',
    explanation: 'Rounds sharp edges of stiff parts that the seal slides over.',
    min: 0,
    max: 0.5,
    unit: 'mm',
  },
  {
    name: 'contact_penalty',
    label: 'Contact stiffness (penalty)',
    explanation:
      'Lower values let the seal slip into stiff parts a little and help the solver finish.',
    min: 10,
    max: 1000,
    unit: '',
  },
  {
    name: 'max_step_mm',
    label: 'Largest step (mm of travel)',
    explanation: 'Smaller steps take longer but help when the run stops at the same place.',
    min: 0.005,
    max: 0.1,
    unit: 'mm',
  },
];

interface Entry {
  text: string;
  /** Whether a wrong value is pointed out: once the field was left or the form submitted. */
  checked: boolean;
}

let nextFormId = 0;

function sameSettings(a: UserSettings, b: UserSettings): boolean {
  return FIELDS.every(({ name }) => a[name] === b[name]);
}

function entriesFor(settings: UserSettings): Record<Field, Entry> {
  const entry = (name: Field): Entry => ({ text: String(settings[name]), checked: false });
  return {
    corner_radius_mm: entry('corner_radius_mm'),
    contact_penalty: entry('contact_penalty'),
    max_step_mm: entry('max_step_mm'),
  };
}

/**
 * The settings a user may change after a run stopped early or failed (contracts/ui-screens.md;
 * REQ-RN-044). Only checks the values and emits the choice; the run step starts the run.
 */
@Component({
  selector: 'app-run-settings-form',
  imports: [MatButtonModule, MatFormFieldModule, MatInputModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './run-settings-form.html',
  styleUrl: './run-settings-form.scss',
})
export class RunSettingsForm {
  /** The values of the last attempt. */
  readonly settings = input.required<UserSettings>();

  /** "Change settings and run again", with three values inside their limits. */
  readonly runAgain = output<UserSettings>();
  /** "Leave as it is". */
  readonly leave = output<void>();

  private readonly id = `run-settings-${nextFormId++}`;

  /** Equal values that arrive again, as when the run is polled, do not reset the entries. */
  private readonly last = computed(() => this.settings(), { equal: sameSettings });
  private readonly entries = linkedSignal(() => entriesFor(this.last()));

  protected readonly rows = computed(() =>
    FIELDS.map((field) => {
      const { text, checked } = this.entries()[field.name];
      const value = parseNumber(text);
      const valid = value >= field.min && value <= field.max;
      const range = `${field.min} to ${field.max}`;
      const unit = field.unit && ` ${field.unit}`;
      return {
        ...field,
        id: `${this.id}-${field.name}`,
        text,
        value,
        valid,
        limits: `${range}${unit || ', no unit'}`,
        error: checked && !valid ? `Enter a number from ${range}${unit}.` : '',
      };
    }),
  );

  protected type(name: Field, event: Event): void {
    this.update(name, { text: (event.target as HTMLInputElement).value });
  }

  protected check(name: Field): void {
    this.update(name, { checked: true });
  }

  protected submit(event: Event): void {
    event.preventDefault();
    FIELDS.forEach(({ name }) => this.check(name));
    const wrong = this.rows().find((row) => !row.valid);
    if (wrong) {
      (event.target as HTMLFormElement)
        .querySelector<HTMLInputElement>(`[name="${wrong.name}"]`)
        ?.focus();
      return;
    }
    const [radius, penalty, step] = this.rows();
    this.runAgain.emit({
      corner_radius_mm: radius.value,
      contact_penalty: penalty.value,
      max_step_mm: step.value,
    });
  }

  private update(name: Field, change: Partial<Entry>): void {
    this.entries.update((all) => ({ ...all, [name]: { ...all[name], ...change } }));
  }
}
