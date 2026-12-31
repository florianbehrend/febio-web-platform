import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  Injector,
  LOCALE_ID,
  afterNextRender,
  computed,
  inject,
  signal,
} from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatDialog } from '@angular/material/dialog';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatSlideToggleModule } from '@angular/material/slide-toggle';
import { firstValueFrom } from 'rxjs';
import { ApiClient } from '../../core/api/api-client';
import { toFormErrors } from '../../core/api/problem';
import { visibleItems } from '../shared/own-items';
import { openHistory } from '../shared/history-panel/history-panel';
import { LastChanged } from '../shared/last-changed/last-changed';
import { staleVersionText } from '../shared/stale-version-banner/stale-version-text';
import { OwnerLabel } from '../shared/owner-label/owner-label';
import { ConfirmDialog, ConfirmDialogData } from '../setups/dialogs/confirm-dialog';
import { MaterialDialog, MaterialDialogData } from './material-dialog';
import { DENSITY_UNIT, MODEL_LABELS, Material, hardnessLabel } from './material-format';
import { MaterialValues } from './material-values';

/**
 * The material library (contracts/ui-screens.md; REQ-SI-030 to REQ-SI-043) with the owners
 * of its materials (spec 006, REQ-OW-030, REQ-OW-031, REQ-OW-035, REQ-OW-036, REQ-OW-038).
 */
@Component({
  selector: 'app-material-library',
  imports: [
    LastChanged,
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
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);
  private readonly injector = inject(Injector);
  private readonly locale = inject(LOCALE_ID);

  protected readonly modelLabels = MODEL_LABELS;
  protected readonly densityUnit = DENSITY_UNIT;
  protected readonly hardnessLabel = hardnessLabel;
  protected readonly materials = signal<Material[] | null>(null);
  protected readonly failed = signal(false);
  protected readonly message = signal('');
  /** "Show everyone's": off shows the user's own, the unowned and the predefined materials. */
  protected readonly showEveryone = signal(false);
  /**
   * The material the user asked to see from the "name is used" message; its row is marked
   * until the switch changes or another action starts (REQ-OW-038).
   */
  protected readonly shownId = signal<string | null>(null);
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
    this.shownId.set(null);
    const asked: { toShow: Material | null } = { toShow: null };
    const saved = await firstValueFrom(
      this.dialog
        .open<MaterialDialog, MaterialDialogData, boolean>(MaterialDialog, {
          data: {
            material,
            // Refused: someone else owns it now; show it as it is (REQ-OW-034).
            forbidden: () => this.load(),
            // Changed in the meantime, and the user gives up what they typed (REQ-GR-075).
            reload: () => this.load(),
            showChanges: () => material && this.showChangesSince(material),
            ofOthers: this.ofOthers(),
            everyoneShown: this.showEveryone(),
            show: (taken) => (asked.toShow = taken),
          },
        })
        .afterClosed(),
    );
    if (saved) {
      this.message.set('');
      this.load();
    }
    if (asked.toShow) {
      this.show(asked.toShow);
    }
  }

  /** The switch was used: the rows change, so the mark of REQ-OW-038 goes. */
  protected setShowEveryone(on: boolean): void {
    this.shownId.set(null);
    this.showEveryone.set(on);
  }

  /** List everyone's materials and put the focus on the row of this one (REQ-OW-038). */
  private show(material: Material): void {
    this.showEveryone.set(true);
    this.shownId.set(material.material_id);
    // After the row exists and the closed dialog has given the focus back to its opener.
    afterNextRender(
      () => this.host.nativeElement.querySelector<HTMLElement>('tbody tr[aria-current]')?.focus(),
      { injector: this.injector },
    );
  }

  /** Who changed what in the material (REQ-CH-070). */
  protected showHistory({ material_id: id, name }: Material): void {
    this.shownId.set(null);
    openHistory(this.dialog, {
      heading: `History of ${name}`,
      load: (cursor) => this.api.listMaterialHistory(id, { cursor }),
    });
  }

  /** What was changed since the version that a refused save named (REQ-CH-074). */
  private showChangesSince({ material_id: id, version: afterVersion }: Material): void {
    openHistory(this.dialog, {
      heading: 'Changes since you opened this material',
      partial: true,
      load: (cursor) => this.api.listMaterialHistory(id, { cursor, afterVersion }),
    });
  }

  protected copy(material: Material): Promise<void> {
    return this.run(() => firstValueFrom(this.api.copyMaterial(material.material_id)));
  }

  protected async remove(material: Material): Promise<void> {
    this.shownId.set(null); // also when the user does not confirm (REQ-OW-038)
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
      await this.run(() =>
        firstValueFrom(this.api.deleteMaterial(material.material_id, material.version)),
      );
    }
  }

  private async run(change: () => Promise<unknown>): Promise<void> {
    this.message.set('');
    this.shownId.set(null);
    try {
      await change();
    } catch (error) {
      const { stale, formError } = toFormErrors(error);
      this.message.set(
        stale ? staleVersionText('material', stale, this.locale) : (formError ?? ''),
      );
    }
    this.load();
  }
}
