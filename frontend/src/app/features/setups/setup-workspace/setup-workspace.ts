import { DecimalPipe } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  Injector,
  afterNextRender,
  computed,
  effect,
  inject,
  signal,
  viewChild,
  viewChildren,
} from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { ActivatedRoute, Router, RouterLink, RouterLinkActive } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatDialog } from '@angular/material/dialog';
import { MatIconModule } from '@angular/material/icon';
import { MatMenuModule } from '@angular/material/menu';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { firstValueFrom } from 'rxjs';
import { ApiClient } from '../../../core/api/api-client';
import { toFormErrors } from '../../../core/api/problem';
import { AuthService } from '../../../core/auth/auth.service';
import { askTransfer, offersTransfer } from '../../administration/ownership/transfer-dialog';
import { NotFound } from '../../../pages/not-found/not-found';
import { NameDialog, NameDialogData } from '../dialogs/name-dialog';
import { ModelViewer } from '../model-viewer/model-viewer';
import { SetupStore } from '../setup.store';
import { LastChanged } from '../../shared/last-changed/last-changed';
import { OwnerLabel } from '../../shared/owner-label/owner-label';
import { askShare } from '../../shared/share-dialog/share-dialog';
import { StaleVersionBanner } from '../../shared/stale-version-banner/stale-version-banner';
import { SETUP_STEPS, isSetupStep } from '../steps';
import { GeometryStep } from '../steps/geometry-step';
import { HELD_STIFF_EXPLANATION, HeldStiffChip } from '../steps/held-stiff-chip';
import { InteractionsStep } from '../steps/interactions-step';
import { LoadsStep } from '../steps/loads-step';
import { MaterialsStep } from '../steps/materials-step';
import { MeshStep } from '../steps/mesh-step';
import { ReadinessStep } from '../steps/readiness-step';

/** Navigation state key set by "Back" and "Next" (REQ-SI-103). */
const FOCUS_HEADING = 'focusHeading';

const NOTHING_HIDDEN: readonly string[] = [];

/**
 * One open setup: its name, the steps, the part list and the 3D preview
 * (contracts/ui-screens.md; REQ-SI-024 to REQ-SI-027, REQ-SI-086, REQ-SI-093 to REQ-SI-095,
 * REQ-SI-097 to REQ-SI-100, REQ-SI-103).
 * A setup of someone else, or of no one, is shown read-only with a banner (REQ-OW-033). An
 * administrator can transfer a setup whose owner is deactivated or missing (REQ-AD-086). Its
 * owner shares it with groups, whose members may change it as well (REQ-GR-030, REQ-GR-073).
 */
@Component({
  selector: 'app-setup-workspace',
  imports: [
    DecimalPipe,
    RouterLink,
    RouterLinkActive,
    MatButtonModule,
    MatIconModule,
    MatMenuModule,
    MatProgressBarModule,
    GeometryStep,
    HeldStiffChip,
    InteractionsStep,
    LastChanged,
    LoadsStep,
    MaterialsStep,
    MeshStep,
    ModelViewer,
    NotFound,
    OwnerLabel,
    ReadinessStep,
    StaleVersionBanner,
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
  private readonly params = toSignal(inject(ActivatedRoute).paramMap, { requireSync: true });
  private readonly injector = inject(Injector);
  private readonly rows = viewChildren<ElementRef<HTMLElement>>('row');
  private readonly panel = viewChild<ElementRef<HTMLElement>>('panel');
  private readonly router = inject(Router);
  private readonly auth = inject(AuthService);
  private readonly heading = viewChild<ElementRef<HTMLElement>>('heading');
  /**
   * Navigation state of "Back" and "Next": the heading of the step they open gets the focus
   * (REQ-SI-103). Read from the navigation that completed, so a cancelled one or a click that
   * opens a new tab leaves nothing behind (review of pull request 57).
   */
  protected readonly focusHeadingState = { [FOCUS_HEADING]: true };

  protected readonly steps = SETUP_STEPS;
  protected readonly heldStiffExplanation = HELD_STIFF_EXPLANATION;
  protected readonly setupId = computed(() => this.params().get('setupId') ?? '');
  protected readonly step = computed(() => {
    const step = this.params().get('step') ?? undefined;
    return isSetupStep(step) ? step : 'geometry';
  });
  /** The steps before and after the current one, for the step footer (REQ-SI-097). */
  protected readonly previous = computed(() => SETUP_STEPS[this.stepIndex() - 1] ?? null);
  protected readonly next = computed(() => SETUP_STEPS[this.stepIndex() + 1] ?? null);
  private readonly stepIndex = computed(() =>
    SETUP_STEPS.findIndex((item) => item.id === this.step()),
  );
  /** Only the Mesh step has the controls of the mesh view, so only there does it apply. */
  protected readonly previewMode = computed(() =>
    this.step() === 'mesh' ? this.store.previewMode() : 'geometry',
  );
  protected readonly hiddenBodyIds = computed(() =>
    this.step() === 'mesh' ? this.store.hiddenBodyIds() : NOTHING_HIDDEN,
  );
  /** Number of findings that keep the setup from being ready. */
  protected readonly toFix = computed(
    () =>
      this.store.setup()?.readiness.findings.filter((finding) => finding.severity === 'blocking')
        .length ?? 0,
  );
  /** "Transfer ownership…" is for an administrator and a setup without an active owner. */
  protected readonly transferOffered = computed(() => {
    const setup = this.store.setup();
    return !!setup && this.auth.isAdministrator() && offersTransfer(setup);
  });
  /** Why the banner's Duplicate failed. */
  protected readonly duplicateError = signal('');
  /** The rename dialog is open; it shows a refusal for the version itself (REQ-GR-075). */
  protected readonly renaming = signal(false);
  /** Why the setup could not be read again from the banner. */
  protected readonly reloadError = signal('');
  /** The row that Tab reaches: the selected one, or the first. */
  protected readonly tabStop = computed(
    () => this.store.selectedPartId() ?? this.store.parts()[0]?.part_id ?? null,
  );

  constructor() {
    effect(() => this.store.load(this.setupId()));
    effect(() => {
      // Only a navigation started here by "Back" or "Next"; not the browser's back button,
      // which restores the state of an earlier entry.
      const navigation = this.router.lastSuccessfulNavigation();
      if (navigation?.trigger === 'imperative' && navigation.extras.state?.[FOCUS_HEADING]) {
        afterNextRender(() => this.focusStepHeading(), { injector: this.injector });
      }
    });
  }

  private focusStepHeading(): void {
    const heading = this.panel()?.nativeElement.querySelector('h2');
    if (heading) {
      heading.tabIndex = -1; // focusable by script, not a tab stop
      heading.focus();
    }
  }

  protected rename(): void {
    this.renaming.set(true);
    this.dialog
      .open<NameDialog, NameDialogData>(NameDialog, {
        data: {
          title: 'Rename setup',
          action: 'Rename',
          initialName: this.store.setup()?.name ?? '',
          save: (name) => this.store.renameSetup(name),
          reload: () => void this.reload(),
        },
      })
      .afterClosed()
      .subscribe(() => this.renaming.set(false));
  }

  /** Choose the groups whose members may change the setup (REQ-GR-073). */
  protected async share(): Promise<void> {
    const setup = this.store.setup();
    if (!setup) {
      return;
    }
    const sent = await askShare(this.dialog, {
      name: setup.name,
      sharedWith: setup.shared_with,
      share: (groupId) => this.api.shareSetup(setup.setup_id, groupId),
      unshare: (groupId) => this.api.unshareSetup(setup.setup_id, groupId),
    });
    // The user may have gone on to another setup by a link in the dialog.
    if (sent && this.setupId() === setup.setup_id) {
      this.store.refresh();
    }
  }

  /** Discard what was typed and show the setup as it is now (REQ-GR-075). */
  protected async reload(): Promise<void> {
    this.reloadError.set('');
    const failure = await this.store.reload();
    if (failure) {
      this.reloadError.set(failure);
    } else {
      // The banner had the focus and is gone.
      afterNextRender(() => this.focusStepHeading(), { injector: this.injector });
    }
  }

  /**
   * Give the setup a new owner (REQ-AD-086). `opener` is the menu button; after a transfer
   * the menu is gone with its only entry, so the focus goes to the name of the setup.
   */
  protected async transfer(opener: { focus(): void }): Promise<void> {
    const setup = this.store.setup();
    if (!setup) {
      return;
    }
    const transferred = await askTransfer(
      this.dialog,
      {
        source: { kind: 'item', item_kind: 'setup', item_id: setup.setup_id },
        what: `Setup "${setup.name}"`,
      },
      () => this.store.refresh(),
    );
    if (transferred) {
      this.heading()?.nativeElement.focus();
    } else {
      opener.focus();
    }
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
