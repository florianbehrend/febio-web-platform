import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatSelect, MatSelectModule } from '@angular/material/select';
import { CommitTypeahead } from '../../../core/forms/commit-typeahead';
import { ApiClient } from '../../../core/api/api-client';
import { MODEL_LABELS, Material, hardnessLabel } from '../../materials/material-format';
import { MaterialValues } from '../../materials/material-values';
import { Part, SetupStore } from '../setup.store';

/**
 * Step 2 of a setup: one material per part (contracts/ui-screens.md; REQ-SI-039,
 * REQ-SI-045 to REQ-SI-049). A part holds a copy of the material's values, so the step
 * shows the copy and says when the library has moved on.
 */
@Component({
  selector: 'app-materials-step',
  imports: [
    RouterLink,
    MatButtonModule,
    MatFormFieldModule,
    MatIconModule,
    MatSelectModule,
    CommitTypeahead,
    MaterialValues,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './materials-step.html',
  styleUrl: './materials-step.scss',
})
export class MaterialsStep {
  protected readonly store = inject(SetupStore);
  private readonly api = inject(ApiClient);

  protected readonly modelLabels = MODEL_LABELS;
  protected readonly hardnessLabel = hardnessLabel;
  protected readonly library = signal<Material[]>([]);
  protected readonly libraryFailed = signal(false);
  /** Why the last change of a part was refused, by part ID. */
  protected readonly errors = signal<Record<string, string>>({});

  constructor() {
    this.loadLibrary();
  }

  protected loadLibrary(): void {
    this.libraryFailed.set(false);
    this.api.listMaterials().subscribe({
      next: (materials) => this.library.set(materials),
      error: () => this.libraryFailed.set(true),
    });
  }

  /** The library material the part's copy came from, while it still exists. */
  protected chosenId(part: Part): string {
    const material = part.material;
    return material && material.library_state !== 'deleted'
      ? (material.source_material_id ?? '')
      : '';
  }

  protected async choose(part: Part, select: MatSelect): Promise<void> {
    if (select.value) {
      await this.assign(part, select.value);
    }
    // After a refusal the select shows what the part really has.
    select.value = this.chosenId(this.current(part));
  }

  protected async assign(part: Part, materialId: string): Promise<void> {
    const errors = await this.store.assignMaterial(part.part_id, materialId);
    this.setError(
      part.part_id,
      errors ? (errors.fieldErrors['material_id'] ?? errors.formError ?? '') : '',
    );
  }

  protected async remove(part: Part): Promise<void> {
    const errors = await this.store.removeMaterial(part.part_id);
    this.setError(part.part_id, errors?.formError ?? '');
  }

  private current(part: Part): Part {
    return this.store.parts().find((p) => p.part_id === part.part_id) ?? part;
  }

  private setError(partId: string, message: string): void {
    this.errors.update((errors) => {
      const next = { ...errors };
      if (message) {
        next[partId] = message;
      } else {
        delete next[partId];
      }
      return next;
    });
  }
}
