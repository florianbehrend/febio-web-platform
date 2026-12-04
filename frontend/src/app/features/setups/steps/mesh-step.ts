import {
  ChangeDetectionStrategy,
  Component,
  effect,
  inject,
  signal,
  untracked,
} from '@angular/core';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { Part, SetupStore } from '../setup.store';
import { parseNumber } from './vector-input';

const NUMBER_MESSAGE = 'Enter a number greater than 0.';

/** The largest bounding-box dimension of a part in mm: the upper limit of its mesh size. */
export function largestDimension(part: Part): number {
  return Math.max(part.dimensions_mm.x, part.dimensions_mm.y, part.dimensions_mm.z);
}

/** A length as the API states it in its messages: six significant digits at most. */
export function formatMm(value: number): string {
  return String(Number(value.toPrecision(6)));
}

/**
 * Step 5 of a setup: the maximum mesh size of each part (contracts/ui-screens.md;
 * REQ-SI-070 to REQ-SI-072). The default comes with the part; a size is saved when focus
 * leaves its field or on Enter.
 */
@Component({
  selector: 'app-mesh-step',
  imports: [MatFormFieldModule, MatInputModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './mesh-step.html',
  styleUrl: './mesh-step.scss',
})
export class MeshStep {
  protected readonly store = inject(SetupStore);

  /** Why the size of a part was not saved, by part ID. */
  protected readonly errors = signal<Record<string, string>>({});
  /** Fields left while another save was running, by part ID (REQ-SI-094). */
  private readonly waiting = new Map<string, HTMLInputElement>();

  constructor() {
    effect(() => {
      if (!this.store.saving()) {
        untracked(() => this.saveWaiting());
      }
    });
  }

  protected limit(part: Part): string {
    return formatMm(largestDimension(part));
  }

  /** Save what was left during a save: field by field, until one of them starts a save. */
  private saveWaiting(): void {
    for (const [partId, input] of [...this.waiting]) {
      if (this.store.saving()) {
        return; // the rest follows when this save has ended
      }
      this.waiting.delete(partId);
      const part = this.store.parts().find((p) => p.part_id === partId);
      if (part) {
        void this.save(part, input);
      }
    }
  }

  /** Check the size and save it when it was changed (on blur or Enter). */
  protected async save(part: Part, input: HTMLInputElement): Promise<void> {
    const value = parseNumber(input.value);
    if (Number.isNaN(value) || value <= 0) {
      this.setError(part.part_id, NUMBER_MESSAGE);
      return;
    }
    if (value > largestDimension(part)) {
      this.setError(
        part.part_id,
        `Enter at most ${this.limit(part)} mm, the largest dimension of the part.`,
      );
      return;
    }
    this.setError(part.part_id, '');
    if (value === part.max_mesh_size_mm) {
      this.waiting.delete(part.part_id);
      return;
    }
    if (this.store.saving()) {
      // Not dropped: saved as soon as the running save has ended.
      this.waiting.set(part.part_id, input);
      return;
    }
    const refused = await this.store.setMeshSize(part.part_id, value);
    this.setError(
      part.part_id,
      refused
        ? [refused.fieldErrors['max_mesh_size_mm'], refused.formError].filter(Boolean).join(' ')
        : '',
    );
  }

  private setError(partId: string, message: string): void {
    this.errors.update((all) => {
      const next = { ...all };
      if (message) {
        next[partId] = message;
      } else {
        delete next[partId];
      }
      return next;
    });
  }
}
