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
  viewChild,
} from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatDialog } from '@angular/material/dialog';
import { MatIconModule } from '@angular/material/icon';
import { MatMenuModule } from '@angular/material/menu';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatSlideToggleModule } from '@angular/material/slide-toggle';
import { firstValueFrom } from 'rxjs';
import { ApiClient } from '../../core/api/api-client';
import { toFormErrors } from '../../core/api/problem';
import { AuthService } from '../../core/auth/auth.service';
import { askTransfer, offersTransfer } from '../administration/ownership/transfer-dialog';
import { visibleItems } from '../shared/own-items';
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
 * An administrator can transfer a material whose owner is deactivated or missing
 * (REQ-AD-086).
 */
@Component({
  selector: 'app-material-library',
  imports: [
    LastChanged,
    MatButtonModule,
    MatIconModule,
    MatMenuModule,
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
  private readonly auth = inject(AuthService);
  private readonly heading = viewChild.required<ElementRef<HTMLElement>>('heading');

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

  /** Raised by each `load()`: the answer to an earlier one is out of date. */
  private loads = 0;

  constructor() {
    this.load();
  }

  protected load(): void {
    this.failed.set(false);
    const load = ++this.loads;
    this.api.listMaterials().subscribe({
      next: (materials) => load === this.loads && this.materials.set(materials),
      error: () => load === this.loads && this.failed.set(true),
    });
  }

  /** Create (`null`) or edit a material; the list is read again after saving. */
  protected async edit(material: Material | null): Promise<void> {
    this.shownId.set(null);
    const asked: { toShow: Material | null; readAgain: boolean } = {
      toShow: null,
      readAgain: false,
    };
    const saved = await firstValueFrom(
      this.dialog
        .open<MaterialDialog, MaterialDialogData, boolean>(MaterialDialog, {
          data: {
            material,
            // Refused: someone else owns it now; show it as it is (REQ-OW-034).
            forbidden: () => this.load(),
            // Changed in the meantime, and the user gives up what they typed (REQ-GR-075).
            reload: () => this.load(),
            // The save may have been made: the row may show an old version (REQ-GR-083).
            outcomeUnknown: () => (asked.readAgain = true),
            // At once: the next action needs the new version (REQ-GR-083).
            changed: (changed) => this.replace(changed),
            ofOthers: this.ofOthers(),
            everyoneShown: this.showEveryone(),
            show: (taken) => (asked.toShow = taken),
          },
        })
        .afterClosed(),
    );
    if (saved) {
      this.message.set('');
    }
    if (saved || asked.readAgain) {
      this.load();
    }
    if (asked.toShow) {
      this.show(asked.toShow);
    }
  }

  private replace(changed: Material): void {
    this.materials.update(
      (materials) =>
        materials &&
        materials.map((row) => (row.material_id === changed.material_id ? changed : row)),
    );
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

  /** "Transfer ownership…" is for an administrator and a material without an active owner. */
  protected transferOffered(material: Material): boolean {
    return this.auth.isAdministrator() && offersTransfer(material);
  }

  /**
   * Give one material a new owner (REQ-AD-086). `opener` is the menu button of the row; after
   * a transfer the menu is gone with its only entry, so the focus goes to the heading.
   */
  protected async transfer(material: Material, opener: { focus(): void }): Promise<void> {
    this.shownId.set(null);
    const transferred = await askTransfer(
      this.dialog,
      {
        source: { kind: 'item', item_kind: 'material', item_id: material.material_id },
        what: `Material "${material.name}"`,
      },
      () => this.load(),
    );
    if (transferred) {
      this.heading().nativeElement.focus();
    } else {
      opener.focus();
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
