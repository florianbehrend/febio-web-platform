import {
  ChangeDetectionStrategy,
  Component,
  computed,
  effect,
  input,
  linkedSignal,
  output,
  signal,
  untracked,
} from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatButtonToggleModule } from '@angular/material/button-toggle';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';
import { CommitTypeahead } from '../../../core/forms/commit-typeahead';

export interface Vector {
  x: number;
  y: number;
  z: number;
}

type Mode = 'axis' | 'components';
type Axis = '+x' | '-x' | '+y' | '-y' | '+z' | '-z';
type Component3 = 'x' | 'y' | 'z';

interface Fields {
  mode: Mode;
  axis: Axis;
  amount: string;
  x: string;
  y: string;
  z: string;
}

let nextErrorId = 0;

const COMPONENTS: Component3[] = ['x', 'y', 'z'];
const AXES: { value: Axis; label: string }[] = [
  { value: '+x', label: '+x' },
  { value: '-x', label: '−x' },
  { value: '+y', label: '+y' },
  { value: '-y', label: '−y' },
  { value: '+z', label: '+z' },
  { value: '-z', label: '−z' },
];

/** A number as text, with a real minus sign. */
export function formatNumber(value: number): string {
  return String(value).replace('-', '−');
}

function sameVector(a: Vector | null, b: Vector | null): boolean {
  return a === b || (!!a && !!b && a.x === b.x && a.y === b.y && a.z === b.z);
}

/** The axis and size of a vector along one axis; null for any other vector. */
function alongAxis(vector: Vector): { axis: Axis; amount: number } | null {
  const moved = COMPONENTS.filter((c) => vector[c] !== 0);
  if (moved.length !== 1) {
    return null;
  }
  const value = vector[moved[0]];
  return { axis: `${value < 0 ? '-' : '+'}${moved[0]}` as Axis, amount: Math.abs(value) };
}

/** "4 mm in −y" along one axis, "(10, 0, −2.5) N" otherwise (REQ-SI-056). */
export function describeVector(vector: Vector, unit: string): string {
  const single = alongAxis(vector);
  if (single) {
    const axis = AXES.find((a) => a.value === single.axis)?.label ?? single.axis;
    return `${formatNumber(single.amount)} ${unit} in ${axis}`;
  }
  return `(${COMPONENTS.map((c) => formatNumber(vector[c])).join(', ')}) ${unit}`;
}

/** The number a user typed, or NaN. A decimal comma is accepted. */
export function parseNumber(text: string): number {
  const trimmed = text.trim().replace(',', '.');
  const value = trimmed === '' ? Number.NaN : Number(trimmed);
  return Number.isFinite(value) ? value : Number.NaN;
}

function fieldsFor(stored: Vector | null, previousMode: Mode | undefined): Fields {
  const single = stored ? alongAxis(stored) : null;
  return {
    mode: stored && !single ? 'components' : (previousMode ?? 'axis'),
    axis: single?.axis ?? '+x',
    amount: single ? String(single.amount) : '',
    x: stored ? String(stored.x) : '',
    y: stored ? String(stored.y) : '',
    z: stored ? String(stored.z) : '',
  };
}

/**
 * A vector entered as "axis + distance" or as three components (contracts/ui-screens.md,
 * Loads). The group is checked and saved when focus leaves it or on Enter (REQ-SI-051 to
 * REQ-SI-053); a zero vector or text is flagged and not sent.
 */
@Component({
  selector: 'app-vector-input',
  imports: [
    MatButtonModule,
    MatButtonToggleModule,
    MatFormFieldModule,
    MatInputModule,
    MatSelectModule,
    CommitTypeahead,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  host: { '(keydown.enter)': 'enter($event)' },
  templateUrl: './vector-input.html',
  styleUrl: './vector-input.scss',
})
export class VectorInput {
  /** "Movement" or "Force". */
  readonly label = input.required<string>();
  /** What the vector belongs to, for the accessible name of the group: the part name. */
  readonly context = input('');
  readonly unit = input.required<string>();
  /** The name of the size in the "axis + distance" form. */
  readonly amountLabel = input('Distance');
  readonly value = input<Vector | null>(null);
  /** Why the server refused the last entry. */
  readonly error = input('');
  /** True while a change of the setup is being saved; an entry made then is saved after it. */
  readonly busy = input(false);
  /** The setup may not be changed (REQ-OW-033): the fields only show the stored value. */
  readonly readOnly = input(false);

  readonly save = output<Vector>();
  readonly remove = output<void>();

  protected readonly errorId = `vector-error-${nextErrorId++}`;
  protected readonly axes = AXES;
  protected readonly components = COMPONENTS;
  protected readonly stored = computed(() => this.value(), { equal: sameVector });
  /** What the fields show; follows the stored value, keeps the chosen form. */
  protected readonly fields = linkedSignal<Vector | null, Fields>({
    source: this.stored,
    computation: (stored, previous) => fieldsFor(stored, previous?.value.mode),
  });
  protected readonly localError = signal('');
  protected readonly summary = computed(() => {
    const stored = this.stored();
    return stored ? describeVector(stored, this.unit()) : `No ${this.label().toLowerCase()}`;
  });

  /** Focus left the group, or Enter was pressed, while another save was running. */
  private waiting = false;

  constructor() {
    effect(() => {
      if (!this.busy() && this.waiting) {
        this.waiting = false;
        untracked(() => this.commit());
      }
    });
  }

  protected set(field: 'amount' | Component3, event: Event): void {
    this.setValue(field, (event.target as HTMLInputElement).value);
  }

  protected setValue(field: 'axis' | 'amount' | Component3, value: string): void {
    this.fields.update((fields) => ({ ...fields, [field]: value }));
  }

  /** Switch the form; what was entered is carried over where it can be. */
  protected setMode(mode: Mode): void {
    const parsed = this.parse();
    const vector = parsed && 'vector' in parsed ? parsed.vector : null;
    this.fields.update((fields) => {
      const carried = vector ? fieldsFor(vector, mode) : fields;
      return {
        ...fields,
        ...(mode === 'components' || (vector && alongAxis(vector)) ? carried : {}),
        mode,
      };
    });
    this.localError.set('');
  }

  protected focusLeft(event: FocusEvent): void {
    const group = event.currentTarget as HTMLElement;
    if (!(event.relatedTarget instanceof Node) || !group.contains(event.relatedTarget)) {
      this.commit();
    }
  }

  /**
   * Enter in a field saves the group; on a button it does what the button does, and on the
   * axis select it opens or picks from the list.
   */
  protected enter(event: Event): void {
    if (event.target instanceof HTMLInputElement) {
      this.commit();
    }
  }

  protected commit(): void {
    if (this.readOnly()) {
      return;
    }
    if (this.busy()) {
      // Not dropped: checked and saved as soon as the running save has ended (REQ-SI-094).
      this.waiting = true;
      return;
    }
    const parsed = this.parse();
    if (parsed === null) {
      this.localError.set('');
    } else if ('error' in parsed) {
      this.localError.set(parsed.error);
    } else {
      this.localError.set('');
      if (!sameVector(parsed.vector, this.stored())) {
        this.save.emit(parsed.vector);
      }
    }
  }

  /** The entered vector, why it cannot be used, or null when nothing was entered. */
  private parse(): { vector: Vector } | { error: string } | null {
    const fields = this.fields();
    if (fields.mode === 'axis') {
      if (fields.amount.trim() === '') {
        return null;
      }
      const amount = parseNumber(fields.amount);
      const name = this.amountLabel().toLowerCase();
      if (Number.isNaN(amount)) {
        return { error: `Enter a number for the ${name}.` };
      }
      if (amount <= 0) {
        return { error: `Enter a ${name} above 0. The axis gives the direction.` };
      }
      const vector: Vector = { x: 0, y: 0, z: 0 };
      vector[fields.axis[1] as Component3] = fields.axis.startsWith('-') ? -amount : amount;
      return { vector };
    }
    const texts = COMPONENTS.map((c) => fields[c]);
    if (texts.every((text) => text.trim() === '')) {
      return null;
    }
    // A component left empty is 0.
    const [x, y, z] = texts.map((text) => (text.trim() === '' ? 0 : parseNumber(text)));
    if ([x, y, z].some(Number.isNaN)) {
      return { error: 'Enter a number for x, y and z.' };
    }
    if (x === 0 && y === 0 && z === 0) {
      return {
        error: `A ${this.label().toLowerCase()} of zero in every direction has no direction.`,
      };
    }
    return { vector: { x, y, z } };
  }
}
