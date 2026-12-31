import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatSelect, MatSelectModule } from '@angular/material/select';
import { MatSlideToggleModule } from '@angular/material/slide-toggle';
import { CommitTypeahead } from '../../../core/forms/commit-typeahead';
import { ApiClient } from '../../../core/api/api-client';
import type { FormErrors } from '../../../core/api/problem';
import { MODEL_LABELS, Material, hardnessLabel } from '../../materials/material-format';
import { MaterialValues } from '../../materials/material-values';
import { visibleItems } from '../../shared/own-items';
import { Part, SetupStore } from '../setup.store';

/**
 * Step 2 of a setup: one material per part (contracts/ui-screens.md; REQ-SI-039,
 * REQ-SI-045 to REQ-SI-049). A part holds a copy of the material's values, so the step
 * shows the copy and says when the library has moved on. The choice list shows the user's
 * own, the unowned and the predefined materials, or every material with "Show everyone's";
 * any of them may be chosen (spec 006, REQ-OW-012, REQ-OW-035).
 */
@Component({
  selector: 'app-materials-step',
  imports: [
    RouterLink,
    MatButtonModule,
    MatFormFieldModule,
    MatIconModule,
    MatSelectModule,
    MatSlideToggleModule,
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
  /** "Show everyone's" for the material choice (REQ-OW-035). */
  protected readonly showEveryone = signal(false);
  /**
   * The materials offered. A material a part already comes from stays in the list even when
   * the switch hides it, so its select can show it.
   */
  protected readonly choices = computed(() => {
    const shown = new Set(
      visibleItems(this.library(), this.showEveryone()).map((m) => m.material_id),
    );
    const chosen = new Set(this.store.parts().map((part) => this.chosenId(part)));
    return this.library().filter((m) => shown.has(m.material_id) || chosen.has(m.material_id));
  });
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
      const errors = await this.assign(part, select.value);
      if (errors?.stale) {
        return; // what the user chose stays (REQ-GR-075)
      }
    }
    // After a refusal the select shows what the part really has.
    select.value = this.chosenId(this.current(part));
  }

  protected async assign(part: Part, materialId: string): Promise<FormErrors | null> {
    const errors = await this.store.assignMaterial(part.part_id, materialId);
    this.setError(
      part.part_id,
      errors ? (errors.fieldErrors['material_id'] ?? errors.formError ?? '') : '',
    );
    return errors;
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
