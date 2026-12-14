import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatDialog } from '@angular/material/dialog';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatSlideToggleModule } from '@angular/material/slide-toggle';
import { firstValueFrom } from 'rxjs';
import { ApiClient } from '../../core/api/api-client';
import { toFormErrors } from '../../core/api/problem';
import { visibleItems } from '../shared/own-items';
import { OwnerLabel } from '../shared/owner-label/owner-label';
import { ConfirmDialog, ConfirmDialogData } from '../setups/dialogs/confirm-dialog';
import { MaterialDialog, MaterialDialogData } from './material-dialog';
import { DENSITY_UNIT, MODEL_LABELS, Material, hardnessLabel } from './material-format';
import { MaterialValues } from './material-values';

/**
 * The material library (contracts/ui-screens.md; REQ-SI-030 to REQ-SI-043) with the owners
 * of its materials (spec 006, REQ-OW-030, REQ-OW-031, REQ-OW-035, REQ-OW-036).
 */
@Component({
  selector: 'app-material-library',
  imports: [
    MatButtonModule,
    MatIconModule,
    MatProgressBarModule,
    MatSlideToggleModule,
    MaterialValues,
    OwnerLabel,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './material-library.html',
  styleUrl: './material-library.scss',
})
export class MaterialLibrary {
  private readonly api = inject(ApiClient);
  private readonly dialog = inject(MatDialog);

  protected readonly modelLabels = MODEL_LABELS;
  protected readonly densityUnit = DENSITY_UNIT;
  protected readonly hardnessLabel = hardnessLabel;
  protected readonly materials = signal<Material[] | null>(null);
  protected readonly failed = signal(false);
  protected readonly message = signal('');
  /** "Show everyone's": off shows the user's own, the unowned and the predefined materials. */
  protected readonly showEveryone = signal(false);
  protected readonly visible = computed(() => {
    const materials = this.materials();
    return materials && visibleItems(materials, this.showEveryone());
  });
  /** The materials of other users; the dialog says whose a taken name is (REQ-OW-037). */
  private readonly ofOthers = computed(() =>
    (this.materials() ?? []).filter(
      (material) => material.owner_display_name !== null && !material.may_change,
    ),
  );
  /** No material of the user's own is listed (REQ-OW-036). */
  protected readonly noOwnItems = computed(
    () => !this.showEveryone() && !(this.materials() ?? []).some((material) => material.may_change),
  );

  constructor() {
    this.load();
  }

  protected load(): void {
    this.failed.set(false);
    this.api.listMaterials().subscribe({
      next: (materials) => this.materials.set(materials),
      error: () => this.failed.set(true),
    });
  }

  /** Create (`null`) or edit a material; the list is read again after saving. */
  protected async edit(material: Material | null): Promise<void> {
    const saved = await firstValueFrom(
      this.dialog
        .open<MaterialDialog, MaterialDialogData, boolean>(MaterialDialog, {
          data: {
            material,
            // Refused: someone else owns it now; show it as it is (REQ-OW-034).
            forbidden: () => this.load(),
            ofOthers: this.ofOthers(),
            everyoneShown: this.showEveryone(),
          },
        })
        .afterClosed(),
    );
    if (saved) {
      this.message.set('');
      this.load();
    }
  }

  protected copy(material: Material): Promise<void> {
    return this.run(() => firstValueFrom(this.api.copyMaterial(material.material_id)));
  }

  protected async remove(material: Material): Promise<void> {
    const confirmed = await firstValueFrom(
      this.dialog
        .open<ConfirmDialog, ConfirmDialogData, boolean>(ConfirmDialog, {
          data: {
            title: 'Delete material?',
            message: `"${material.name}" is removed from the library. Parts that use it keep their copy of its values.`,
            action: 'Delete',
          },
        })
        .afterClosed(),
    );
    if (confirmed) {
      await this.run(() => firstValueFrom(this.api.deleteMaterial(material.material_id)));
    }
  }

  private async run(change: () => Promise<unknown>): Promise<void> {
    this.message.set('');
    try {
      await change();
    } catch (error) {
      this.message.set(toFormErrors(error).formError ?? '');
    }
    this.load();
  }
}
