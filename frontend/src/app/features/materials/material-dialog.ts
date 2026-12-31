import {
  ChangeDetectionStrategy,
  ChangeDetectorRef,
  Component,
  DestroyRef,
  ElementRef,
  Injector,
  afterNextRender,
  computed,
  inject,
  signal,
} from '@angular/core';
import { takeUntilDestroyed, toSignal } from '@angular/core/rxjs-interop';
import {
  AbstractControl,
  FormControl,
  NonNullableFormBuilder,
  ReactiveFormsModule,
  ValidatorFn,
} from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatCheckboxModule } from '@angular/material/checkbox';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';
import { CommitTypeahead } from '../../core/forms/commit-typeahead';
import { firstValueFrom } from 'rxjs';
import { ApiClient } from '../../core/api/api-client';
import type { ApiSchemas } from '../../core/api/api-client';
import { StaleVersion, isConflict, isForbidden, toFormErrors } from '../../core/api/problem';
import {
  StaleItemError,
  outcomeUnknown,
  versionAfterLostAnswer,
} from '../../core/api/version-check';
import { StaleVersionBanner } from '../shared/stale-version-banner/stale-version-banner';
import {
  DENSITY_UNIT,
  MAX_SHORE_A,
  MIN_SHORE_A,
  MODELS,
  MODEL_LABELS,
  Material,
  MaterialModel,
  PARAMETER_FIELDS,
  ParameterKey,
  yeohWarnings,
} from './material-format';

export interface MaterialDialogData {
  /** The material to edit, or null to create one. */
  material: Material | null;
  /**
   * Called when saving is refused because the user may not change the material (403), so the
   * caller can show the material as it is now (REQ-OW-034). The dialog stays open.
   */
  forbidden?: () => void;
  /**
   * Called when the material was changed in the meantime and the user wants to see it as it is
   * now; the dialog then closes without saving (REQ-GR-075).
   */
  reload?: () => void;
  /**
   * Called when a save may have been made although its answer was lost, so the caller can read
   * the material again once the dialog has closed, also when the user cancels (REQ-GR-083).
   */
  outcomeUnknown?: () => void;
  /** Called with the material as an edit saved it, before the dialog closes. */
  changed?: (material: Material) => void;
  /**
   * The materials of other users, so a name one of them uses can be explained (REQ-OW-037).
   */
  ofOthers?: readonly Material[];
  /** Whether the list behind the dialog shows them ("Show everyone's" is on). */
  everyoneShown?: boolean;
  /**
   * Called with the material of another user that has the wanted name, when the user chooses
   * to go to it; the dialog then closes without saving (REQ-OW-038). Without it the action
   * is not offered.
   */
  show?: (material: Material) => void;
}

export const MAX_NAME_LENGTH = 100;
const ABOVE_ZERO = 'Enter a number above 0.';
const SHORE_A_RANGE = `Enter a Shore A hardness from ${MIN_SHORE_A} to ${MAX_SHORE_A}.`;

/**
 * A number within limits; the error carries the sentence to show. These checks repeat what
 * the API enforces (contracts/ui-screens.md); the API stays the authority.
 */
function numberCheck(valid: (value: number) => boolean, message: string): ValidatorFn {
  return (control: AbstractControl<number | null>) => {
    const value = control.value;
    return typeof value === 'number' && Number.isFinite(value) && valid(value) ? null : { message };
  };
}

const positive = numberCheck((v) => v > 0, ABOVE_ZERO);
const anyNumber = numberCheck(() => true, 'Enter a number.');

/**
 * Create or edit a material (REQ-SI-033 to REQ-SI-036, REQ-SI-041 to REQ-SI-043).
 * Closes with `true` once the material was saved.
 */
@Component({
  selector: 'app-material-dialog',
  imports: [
    ReactiveFormsModule,
    MatButtonModule,
    MatCheckboxModule,
    MatDialogModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    MatSelectModule,
    CommitTypeahead,
    StaleVersionBanner,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <h2 mat-dialog-title>{{ data.material ? 'Edit material' : 'New material' }}</h2>
    <form [formGroup]="form" (ngSubmit)="submit()" novalidate>
      <mat-dialog-content class="fields">
        <mat-form-field appearance="outline" hideRequiredMarker>
          <mat-label>Name</mat-label>
          <input
            matInput
            name="name"
            formControlName="name"
            [maxlength]="maxLength"
            cdkFocusInitial
            required
          />
          <mat-error>{{ message(form.controls.name) }}</mat-error>
        </mat-form-field>

        <mat-form-field appearance="outline">
          <mat-label>Model</mat-label>
          <mat-select appCommitTypeahead name="model" formControlName="model">
            @for (model of models; track model) {
              <mat-option [value]="model">{{ modelLabels[model] }}</mat-option>
            }
          </mat-select>
        </mat-form-field>

        <mat-form-field appearance="outline" hideRequiredMarker>
          <mat-label>Density</mat-label>
          <input
            matInput
            type="number"
            step="any"
            name="density_kg_m3"
            formControlName="density_kg_m3"
            required
          />
          <span matTextSuffix>{{ densityUnit }}</span>
          <mat-error>{{ message(form.controls.density_kg_m3) }}</mat-error>
        </mat-form-field>

        @if (form.controls.model.value === 'neo_hooke') {
          <mat-checkbox formControlName="from_hardness">From Shore A hardness</mat-checkbox>
          @if (form.controls.from_hardness.value) {
            <mat-form-field appearance="outline" hideRequiredMarker>
              <mat-label>Hardness</mat-label>
              <input
                matInput
                type="number"
                step="any"
                name="shore_a"
                formControlName="shore_a"
                required
              />
              <span matTextSuffix>Shore A</span>
              <mat-hint
                >{{ minShoreA }} to {{ maxShoreA }}. Fills in C10 and the bulk modulus.</mat-hint
              >
              <mat-error>{{ message(form.controls.shore_a) }}</mat-error>
            </mat-form-field>
          }
        }

        <ng-container formGroupName="parameters">
          @for (field of fields[form.controls.model.value]; track field.key) {
            <mat-form-field appearance="outline" hideRequiredMarker>
              <mat-label>{{ field.label }}</mat-label>
              <input
                matInput
                type="number"
                step="any"
                [name]="field.key"
                [formControlName]="field.key"
                required
              />
              @if (field.unit) {
                <span matTextSuffix>{{ field.unit }}</span>
              }
              @if (field.hint) {
                <mat-hint>{{ field.hint }}</mat-hint>
              }
              <mat-error>{{ message(form.controls.parameters.controls[field.key]) }}</mat-error>
            </mat-form-field>
          }
        </ng-container>

        @if (changedByHand()) {
          <p class="note">
            C10 or the bulk modulus was changed by hand, so the material will not be labelled
            “estimated from hardness”.
          </p>
        }

        <!-- Always in the page, so that a warning that appears is announced (REQ-SI-108). -->
        <div class="warnings" role="status">
          @for (warning of warnings(); track warning) {
            <p class="warning">
              <mat-icon aria-hidden="true">warning</mat-icon>
              <span>{{ warning }}</span>
            </p>
          }
        </div>

        @if (stale(); as stale) {
          <app-stale-version-banner item="material" [stale]="stale" (discard)="discard()" />
        }
        <p class="message" role="alert">{{ formMessage() }}</p>
        @if (data.show && nameTakenByOther(); as taken) {
          <button mat-stroked-button type="button" class="show" (click)="showTaken(taken)">
            Discard and show it
          </button>
        }
      </mat-dialog-content>
      <mat-dialog-actions align="end">
        <button mat-button type="button" mat-dialog-close>Cancel</button>
        <button mat-flat-button type="submit" [disabled]="busy()">Save</button>
      </mat-dialog-actions>
    </form>
  `,
  styles: `
    .fields {
      display: flex;
      flex-direction: column;
      gap: var(--app-space-2);
      min-width: min(400px, 72vw);
      padding-top: var(--app-space-2);
    }

    .note {
      max-width: 44ch;
      margin: 0;
      color: var(--mat-sys-on-surface-variant);
      font: var(--mat-sys-body-small);
    }

    .warnings {
      display: flex;
      flex-direction: column;
      flex-shrink: 0;
      gap: var(--app-space-2);
    }

    .warning {
      display: flex;
      align-items: start;
      gap: var(--app-space-2);
      max-width: 44ch;
      margin: 0;
      font: var(--mat-sys-body-medium);
    }

    .warning mat-icon {
      flex: none;
      color: var(--mat-sys-tertiary);
    }

    /* What a refused save scrolls to keeps a little room to the edge (REQ-SI-109). */
    .show,
    .message,
    mat-form-field {
      scroll-margin-block: var(--app-space-2);
    }

    /* A form taller than the dialog must scroll, not squeeze the message into the button. */
    .show {
      flex-shrink: 0;
      align-self: start;
    }

    app-stale-version-banner {
      flex-shrink: 0;
      max-width: 44ch;
    }

    .message {
      flex-shrink: 0;
      min-height: 1lh;
      margin: 0;
      color: var(--mat-sys-error);
      font: var(--mat-sys-body-medium);
    }
  `,
})
export class MaterialDialog {
  protected readonly data = inject<MaterialDialogData>(MAT_DIALOG_DATA);
  private readonly ref = inject<MatDialogRef<MaterialDialog, boolean>>(MatDialogRef);
  private readonly api = inject(ApiClient);
  private readonly changes = inject(ChangeDetectorRef);
  private readonly destroyRef = inject(DestroyRef);
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);
  private readonly injector = inject(Injector);

  protected readonly maxLength = MAX_NAME_LENGTH;
  protected readonly models = MODELS;
  protected readonly modelLabels = MODEL_LABELS;
  protected readonly fields = PARAMETER_FIELDS;
  protected readonly densityUnit = DENSITY_UNIT;
  protected readonly minShoreA = MIN_SHORE_A;
  protected readonly maxShoreA = MAX_SHORE_A;
  protected readonly busy = signal(false);
  /** The version the next save names. */
  private version = this.data.material?.version ?? 0;
  /** The answer to the last save was lost: it may have been made (REQ-GR-083). */
  private lostAnswer = false;
  protected readonly formMessage = signal('');
  /** Who changed the material in the meantime, after the last save was refused for it. */
  protected readonly stale = signal<StaleVersion | null>(null);
  /** The material of another user that has the name the last save was refused for. */
  protected readonly nameTakenByOther = signal<Material | null>(null);

  /**
   * The last estimate: a hardness and the coefficients it gave. The material is stored as
   * "estimated from hardness" only while the form still holds exactly these (REQ-SI-043).
   */
  private readonly estimated = signal<{ shoreA: number; c10: number; bulk: number } | null>(null);
  private estimateCalls = 0;

  protected readonly form = this.buildForm();
  /**
   * Changes with every value of the form, whatever set it. What the template derives from the
   * values reads it, so that it never depends on something else re-rendering the dialog.
   *
   * Switching a field on or off does not change it (`setEnabled` uses `emitEvent: false`).
   * That is safe only because `enableFields` runs in the subscriptions of `model` and
   * `from_hardness`, which fire before the form emits its own `valueChanges`. Anything else
   * that switches a field on or off must let the form emit, or the note goes stale.
   */
  private readonly formValues = toSignal(this.form.valueChanges);

  /** What is worth a second look in the entered Yeoh values; saving stays possible (REQ-SI-108). */
  protected readonly warnings = computed(() => {
    this.formValues();
    const { model, parameters } = this.form.controls;
    return model.value === 'yeoh' ? yeohWarnings(parameters.getRawValue()) : [];
  });

  /** The coefficients of the estimate for the entered hardness were changed by hand. */
  protected readonly changedByHand = computed(() => {
    this.formValues();
    const shoreA = this.form.controls.shore_a;
    return shoreA.enabled && shoreA.value === this.estimated()?.shoreA && !this.estimateShown();
  });

  constructor() {
    const { model, from_hardness: fromHardness, shore_a: shoreA } = this.form.controls;
    const stored = this.form.controls.parameters.getRawValue();
    if (shoreA.value !== null && stored.c10_mpa !== null && stored.bulk_modulus_mpa !== null) {
      // A stored hardness belongs to the stored coefficients.
      this.estimated.set({
        shoreA: shoreA.value,
        c10: stored.c10_mpa,
        bulk: stored.bulk_modulus_mpa,
      });
    }
    this.enableFields();
    const untilClosed = takeUntilDestroyed(this.destroyRef);
    model.valueChanges.pipe(untilClosed).subscribe(() => this.enableFields());
    fromHardness.valueChanges.pipe(untilClosed).subscribe(() => {
      this.enableFields();
      void this.estimate();
    });
    shoreA.valueChanges.pipe(untilClosed).subscribe(() => {
      shoreA.markAsTouched(); // the range is stated at once, not only after leaving the field
      void this.estimate();
    });
  }

  private buildForm() {
    const fb = inject(NonNullableFormBuilder);
    const material = this.data.material;
    const stored = (material?.parameters ?? {}) as Partial<Record<ParameterKey, number>>;
    const number = (value: number | null | undefined, check: ValidatorFn) =>
      fb.control<number | null>(value ?? null, check);
    return fb.group({
      name: [
        material?.name ?? '',
        (c: AbstractControl<string>) => (c.value.trim() ? null : { message: 'Enter a name.' }),
      ],
      model: fb.control<MaterialModel>(material?.model ?? 'linear_elastic'),
      density_kg_m3: number(material?.density_kg_m3, positive),
      from_hardness: material?.estimated_from_shore_a != null,
      shore_a: number(
        material?.estimated_from_shore_a,
        numberCheck((v) => v >= MIN_SHORE_A && v <= MAX_SHORE_A, SHORE_A_RANGE),
      ),
      parameters: fb.group({
        youngs_modulus_mpa: number(stored.youngs_modulus_mpa, positive),
        poissons_ratio: number(
          stored.poissons_ratio,
          numberCheck((v) => v >= 0 && v < 0.5, 'Enter a number from 0 to below 0.5.'),
        ),
        c10_mpa: number(stored.c10_mpa, positive),
        c01_mpa: number(
          stored.c01_mpa,
          numberCheck((v) => v >= 0, 'Enter a number of 0 or above.'),
        ),
        // The higher Yeoh coefficients may be zero or negative (REQ-SI-044).
        c20_mpa: number(stored.c20_mpa, anyNumber),
        c30_mpa: number(stored.c30_mpa, anyNumber),
        bulk_modulus_mpa: number(stored.bulk_modulus_mpa, positive),
      }),
    });
  }

  /** The sentence under a field: what the server said, or the client-side check. */
  protected message(control: AbstractControl): string {
    const errors = control.errors ?? {};
    return String(errors['server'] ?? errors['message'] ?? '');
  }

  /** Only the fields of the chosen model take part in checking and saving (REQ-SI-033). */
  private enableFields(): void {
    const { model, from_hardness: fromHardness, shore_a: shoreA, parameters } = this.form.controls;
    const used = new Set<string>(PARAMETER_FIELDS[model.value].map((field) => field.key));
    for (const [key, control] of Object.entries(parameters.controls)) {
      this.setEnabled(control, used.has(key));
    }
    this.setEnabled(shoreA, model.value === 'neo_hooke' && fromHardness.value);
  }

  private setEnabled(control: AbstractControl, enabled: boolean): void {
    if (enabled !== control.enabled) {
      if (enabled) {
        control.enable({ emitEvent: false });
      } else {
        control.disable({ emitEvent: false });
      }
    }
  }

  /** Fill C10 and the bulk modulus from a valid hardness (REQ-SI-041, REQ-SI-042). */
  private async estimate(): Promise<void> {
    const shoreA = this.form.controls.shore_a;
    const hardness = shoreA.value;
    if (shoreA.disabled || shoreA.invalid || hardness === null || this.estimateShown()) {
      return;
    }
    const call = ++this.estimateCalls;
    try {
      const estimate = await firstValueFrom(this.api.estimateNeoHookeFromHardness(hardness));
      if (call !== this.estimateCalls || shoreA.value !== hardness) {
        return; // another hardness was entered in the meantime
      }
      this.estimated.set({
        shoreA: hardness,
        c10: estimate.c10_mpa,
        bulk: estimate.bulk_modulus_mpa,
      });
      this.form.controls.parameters.patchValue({
        c10_mpa: estimate.c10_mpa,
        bulk_modulus_mpa: estimate.bulk_modulus_mpa,
      });
    } catch (error) {
      if (call === this.estimateCalls) {
        const errors = toFormErrors(error);
        this.showServerError(shoreA, errors.fieldErrors['shore_a'] ?? errors.formError ?? '');
      }
    }
    this.changes.markForCheck();
  }

  /** The form holds the entered hardness and exactly the coefficients estimated from it. */
  private estimateShown(): boolean {
    const { shore_a: shoreA, parameters } = this.form.controls;
    const estimated = this.estimated();
    return (
      shoreA.enabled &&
      estimated !== null &&
      shoreA.value === estimated.shoreA &&
      parameters.controls.c10_mpa.value === estimated.c10 &&
      parameters.controls.bulk_modulus_mpa.value === estimated.bulk
    );
  }

  protected async submit(): Promise<void> {
    if (this.busy()) {
      return;
    }
    // What an earlier save was refused for is no longer the reason (REQ-SI-109).
    this.formMessage.set('');
    this.nameTakenByOther.set(null);
    this.stale.set(null);
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      this.revealRefusal();
      return;
    }
    this.busy.set(true);
    const value = this.form.getRawValue();
    const body = {
      name: value.name.trim(),
      model: value.model,
      density_kg_m3: value.density_kg_m3,
      // Disabled controls are left out: only the parameters of the model are sent.
      parameters: this.form.controls.parameters.value,
      // Not for coefficients the user changed: the label would claim too much (REQ-SI-043).
      estimated_from_shore_a: this.estimateShown() ? value.shore_a : null,
    } as ApiSchemas['MaterialInput'];
    const material = this.data.material;
    try {
      if (material) {
        const changed = await this.update(material.material_id, body);
        this.data.changed?.(changed);
      } else {
        await firstValueFrom(this.api.createMaterial(body));
      }
      this.ref.close(true);
    } catch (error) {
      if (outcomeUnknown(error)) {
        this.data.outcomeUnknown?.();
      }
      this.showRefusal(error, body.name);
    }
    this.busy.set(false);
    this.changes.markForCheck();
  }

  private async update(materialId: string, body: ApiSchemas['MaterialInput']): Promise<Material> {
    if (this.lostAnswer) {
      const current = await firstValueFrom(this.api.getMaterial(materialId));
      this.version = versionAfterLostAnswer(current, this.version);
      this.lostAnswer = false;
    }
    try {
      return await firstValueFrom(this.api.updateMaterial(materialId, this.version, body));
    } catch (error) {
      this.lostAnswer = outcomeUnknown(error);
      throw error;
    }
  }

  private showRefusal(error: unknown, name: string): void {
    const errors = error instanceof StaleItemError ? error.toFormErrors() : toFormErrors(error);
    if (errors.stale) {
      this.stale.set(errors.stale); // its banner takes the focus, which also scrolls to it
      return;
    }
    const taken = isConflict(error) ? this.ofOtherUser(name) : null;
    const owner = taken?.owner_display_name ?? null;
    this.nameTakenByOther.set(taken);
    this.showErrors(
      owner === null ? errors : { fieldErrors: {}, formError: this.nameTakenBy(owner) },
    );
    if (isForbidden(error)) {
      this.data.forbidden?.();
    }
    this.revealRefusal();
  }

  /** Leave without saving and let the caller show the material as it is now (REQ-GR-075). */
  protected discard(): void {
    this.data.reload?.();
    this.ref.close(false);
  }

  /**
   * Once the refusal is rendered, scroll to what explains it: a form taller than the dialog
   * can hide it, and "Save" then seems to do nothing (REQ-SI-109). The action under the
   * message comes first, so that both are in view; without a message for the form, the first
   * field that has one.
   */
  private revealRefusal(): void {
    afterNextRender(
      {
        read: () => {
          const dialog = this.host.nativeElement;
          const target =
            dialog.querySelector('.show') ??
            dialog.querySelector(
              this.formMessage() ? '.message' : 'mat-form-field.mat-form-field-invalid',
            );
          target?.scrollIntoView({ block: 'nearest' });
        },
      },
      { injector: this.injector },
    );
  }

  /**
   * Another user's material that uses this name, or null (REQ-OW-037). Names are compared
   * without letter case, as the API does (REQ-SI-035).
   */
  private ofOtherUser(name: string): Material | null {
    const wanted = name.toLowerCase();
    return (
      (this.data.ofOthers ?? []).find((material) => material.name.toLowerCase() === wanted) ?? null
    );
  }

  /** Leave without saving and let the caller show the material that has the name (REQ-OW-038). */
  protected showTaken(material: Material): void {
    this.data.show?.(material);
    this.ref.close(false);
  }

  /** Whose material has the name, and where to find it while the list hides it (REQ-OW-037). */
  private nameTakenBy(owner: string): string {
    const advice = this.data.everyoneShown
      ? 'Choose a different name.'
      : 'Turn on "Show everyone\'s" to see it, or choose a different name.';
    return `This name is used by a material of ${owner}. ${advice}`;
  }

  /** Each server message goes under its field; the rest is shown for the form (REQ-SI-092). */
  private showErrors(errors: ReturnType<typeof toFormErrors>): void {
    const unmatched = errors.formError ? [errors.formError] : [];
    for (const [path, message] of Object.entries(errors.fieldErrors)) {
      const control = this.controlAt(path);
      if (control?.enabled) {
        this.showServerError(control, message);
      } else {
        unmatched.push(message);
      }
    }
    this.formMessage.set(unmatched.join(' '));
  }

  private controlAt(path: string): AbstractControl | null {
    if (path === 'estimated_from_shore_a') {
      return this.form.controls.shore_a;
    }
    const control = this.form.get(path);
    return control instanceof FormControl ? control : null;
  }

  private showServerError(control: AbstractControl, message: string): void {
    if (message) {
      control.setErrors({ server: message });
      control.markAsTouched();
    }
  }
}
