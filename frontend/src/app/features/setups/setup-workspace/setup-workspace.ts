import { DecimalPipe } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  computed,
  effect,
  inject,
  signal,
  viewChildren,
} from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { ActivatedRoute, Router, RouterLink, RouterLinkActive } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatDialog } from '@angular/material/dialog';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { firstValueFrom } from 'rxjs';
import { ApiClient } from '../../../core/api/api-client';
import { toFormErrors } from '../../../core/api/problem';
import { NotFound } from '../../../pages/not-found/not-found';
import { NameDialog, NameDialogData } from '../dialogs/name-dialog';
import { ModelViewer } from '../model-viewer/model-viewer';
import { SetupStore } from '../setup.store';
import { SETUP_STEPS, isSetupStep } from '../steps';
import { GeometryStep } from '../steps/geometry-step';
import { HELD_STIFF_EXPLANATION, HeldStiffChip } from '../steps/held-stiff-chip';
import { InteractionsStep } from '../steps/interactions-step';
import { LoadsStep } from '../steps/loads-step';
import { MaterialsStep } from '../steps/materials-step';
import { MeshStep } from '../steps/mesh-step';
import { ReadinessStep } from '../steps/readiness-step';

/**
 * One open setup: its name, the steps, the part list and the 3D preview
 * (contracts/ui-screens.md; REQ-SI-024 to REQ-SI-027, REQ-SI-086, REQ-SI-093 to REQ-SI-095).
 * A setup of someone else, or of no one, is shown read-only with a banner (REQ-OW-033).
 */
@Component({
  selector: 'app-setup-workspace',
  imports: [
    DecimalPipe,
    RouterLink,
    RouterLinkActive,
    MatButtonModule,
    MatIconModule,
    MatProgressBarModule,
    GeometryStep,
    HeldStiffChip,
    InteractionsStep,
    LoadsStep,
    MaterialsStep,
    MeshStep,
    ModelViewer,
    NotFound,
    ReadinessStep,
  ],
  providers: [SetupStore],
  changeDetection: ChangeDetectionStrategy.OnPush,
  host: { '(document:keydown.escape)': 'store.clearSelection()' },
  templateUrl: './setup-workspace.html',
  styleUrl: './setup-workspace.scss',
})
export class SetupWorkspace {
  protected readonly store = inject(SetupStore);
  private readonly dialog = inject(MatDialog);
  private readonly api = inject(ApiClient);
  private readonly router = inject(Router);
  private readonly params = toSignal(inject(ActivatedRoute).paramMap, { requireSync: true });
  private readonly rows = viewChildren<ElementRef<HTMLElement>>('row');

  protected readonly steps = SETUP_STEPS;
  protected readonly heldStiffExplanation = HELD_STIFF_EXPLANATION;
  protected readonly setupId = computed(() => this.params().get('setupId') ?? '');
  protected readonly step = computed(() => {
    const step = this.params().get('step') ?? undefined;
    return isSetupStep(step) ? step : 'geometry';
  });
  /** Number of findings that keep the setup from being ready. */
  protected readonly toFix = computed(
    () =>
      this.store.setup()?.readiness.findings.filter((finding) => finding.severity === 'blocking')
        .length ?? 0,
  );
  /** Why the banner's Duplicate failed. */
  protected readonly duplicateError = signal('');
  /** The row that Tab reaches: the selected one, or the first. */
  protected readonly tabStop = computed(
    () => this.store.selectedPartId() ?? this.store.parts()[0]?.part_id ?? null,
  );

  constructor() {
    effect(() => this.store.load(this.setupId()));
  }

  protected rename(): void {
    this.dialog.open<NameDialog, NameDialogData>(NameDialog, {
      data: {
        title: 'Rename setup',
        action: 'Rename',
        initialName: this.store.setup()?.name ?? '',
        save: (name) => this.store.renameSetup(name),
      },
    });
  }

  /** Make an own copy of the setup and open it (REQ-OW-033, REQ-OW-003). */
  protected async duplicate(): Promise<void> {
    this.duplicateError.set('');
    try {
      const copy = await firstValueFrom(this.api.duplicateSetup(this.setupId()));
      await this.router.navigate(['/setups', copy.setup_id, 'geometry']);
    } catch (error) {
      this.duplicateError.set(toFormErrors(error).formError ?? '');
    }
  }

  protected picked(bodyId: string | null): void {
    if (bodyId === null) {
      this.store.clearSelection();
    } else {
      this.store.selectBody(bodyId);
      // A part picked in the preview may be outside the visible part of the list. Only
      // then: a part selected by working in a step must not scroll the page away from it.
      const index = this.store.parts().findIndex((p) => p.part_id === this.store.selectedPartId());
      this.rows()[index]?.nativeElement.scrollIntoView?.({ block: 'nearest' });
    }
  }

  /** Arrow keys move through the rows; Enter or Space selects (REQ-SI-095). */
  protected rowKey(event: KeyboardEvent, index: number): void {
    const rows = this.rows();
    const move = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (move !== undefined) {
      event.preventDefault();
      rows[Math.min(Math.max(index + move, 0), rows.length - 1)]?.nativeElement.focus();
    } else if (event.key === 'Home' || event.key === 'End') {
      event.preventDefault();
      rows[event.key === 'Home' ? 0 : rows.length - 1]?.nativeElement.focus();
    } else if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      this.store.select(this.store.parts()[index].part_id);
    }
  }
}
