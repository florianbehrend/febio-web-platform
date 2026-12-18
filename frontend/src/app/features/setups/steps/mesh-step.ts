import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { Part, SetupStore } from '../setup.store';
import { parseNumber } from './vector-input';

/** The smallest maximum mesh size in mm that the API accepts (REQ-SI-072). */
const MIN_MESH_SIZE_MM = 0.01;

const NUMBER_MESSAGE = `Enter a number of at least ${MIN_MESH_SIZE_MM} mm.`;

/** The largest bounding-box dimension of a part in mm: the upper limit of its mesh size. */
export function largestDimension(part: Part): number {
  return Math.max(part.dimensions_mm.x, part.dimensions_mm.y, part.dimensions_mm.z);
}

/**
 * An upper limit in mm as it is shown: four decimals, never rounded up, so that the value
 * shown is itself accepted (REQ-SI-072). A limit below the last shown digit is shown in full.
 */
export function formatLimit(limit: number): string {
  let shown = Number(limit.toFixed(4));
  if (shown > limit) {
    shown = Number((shown - 1e-4).toFixed(4));
  }
  return String(shown > 0 && shown <= limit ? shown : limit);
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

  protected readonly minimum = MIN_MESH_SIZE_MM;

  /**
   * Whether the part is smaller than the smallest size allowed: then no size can be given, and
   * it keeps its default of 0.01 mm (data-model.md, REQ-SI-072).
   */
  protected tooSmall(part: Part): boolean {
    return largestDimension(part) < MIN_MESH_SIZE_MM;
  }

  protected limit(part: Part): string {
    return formatLimit(largestDimension(part));
  }

  /**
   * Check the size and save it when it was changed (on blur or Enter). During another save
   * the store keeps it and sends it afterwards, also when this step has been left by then
   * (REQ-SI-094).
   */
  protected async save(part: Part, input: HTMLInputElement): Promise<void> {
    if (this.tooSmall(part)) {
      return;
    }
    const value = parseNumber(input.value);
    if (Number.isNaN(value) || value < MIN_MESH_SIZE_MM) {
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
      this.store.keepMeshSize(part.part_id);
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
