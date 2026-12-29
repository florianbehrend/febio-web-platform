import { DatePipe, DecimalPipe } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  computed,
  effect,
  inject,
  signal,
} from '@angular/core';
import { RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatCheckboxModule } from '@angular/material/checkbox';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import type { MeshViewDto } from '../../../core/api/api-client';
import type { FormErrors } from '../../../core/api/problem';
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

/** The time since a generation was started, in whole seconds (REQ-ME-064). */
export function formatElapsed(ms: number): string {
  const seconds = Math.max(0, Math.floor(ms / 1000));
  return seconds < 60 ? `${seconds} s` : `${Math.floor(seconds / 60)} min ${seconds % 60} s`;
}

/** How long a generation took: ms, then seconds with one decimal, then minutes (REQ-ME-030). */
export function formatDuration(ms: number): string {
  const rounded = Math.round(ms);
  if (rounded < 1000) {
    return `${rounded} ms`;
  }
  return rounded < 60_000 ? `${Math.floor(rounded / 100) / 10} s` : formatElapsed(rounded);
}

/** "A", "A and B", "A, B and C". */
function joinNames(names: string[]): string {
  return names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names.at(-1)}`;
}

type MeshPartStats = NonNullable<MeshViewDto['parts']>[number];

const MESH_STATES: Record<string, string> = {
  generating: 'Generating',
  ready: 'Ready',
  out_of_date: 'Out of date',
  failed: 'Failed',
};

/**
 * Step 5 of a setup: the maximum mesh size of each part (contracts/ui-screens.md;
 * REQ-SI-070 to REQ-SI-072). The default comes with the part; a size is saved when focus
 * leaves its field or on Enter.
 */
@Component({
  selector: 'app-mesh-step',
  imports: [
    RouterLink,
    MatButtonModule,
    MatCheckboxModule,
    MatFormFieldModule,
    MatInputModule,
    DatePipe,
    DecimalPipe,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './mesh-step.html',
  styleUrl: './mesh-step.scss',
})
export class MeshStep {
  protected readonly store = inject(SetupStore);

  /** Why the size of a part was not saved, by part ID. */
  protected readonly errors = signal<Record<string, string>>({});

  protected readonly minimum = MIN_MESH_SIZE_MM;

  protected readonly mesh = computed((): MeshViewDto | null => this.store.setup()?.mesh ?? null);

  /** Revolution analysis of the geometry; a start needs it ready (REQ-ME-016). */
  protected readonly analysis = computed(() => this.store.setup()?.geometry_analysis ?? null);

  /**
   * Why the last start, delete or dismiss was refused. A start refused while the analysis was
   * not ready is about the analysis, so it goes once the analysis is ready (REQ-ME-016).
   */
  private readonly refused = signal<{ message: string; untilAnalysisReady: boolean } | null>(null);

  protected readonly refusal = computed(() => {
    const refused = this.refused();
    if (!refused || (refused.untilAnalysisReady && this.analysis()?.state === 'ready')) {
      return null;
    }
    return refused.message;
  });

  /** The current time, ticking each second while a mesh is generated (REQ-ME-064). */
  private readonly now = signal(Date.now());

  /**
   * The time since the generation started (REQ-ME-064). Kept out of the live region of the
   * state, which a screen reader would otherwise read out every second (REQ-ME-065).
   */
  protected readonly elapsed = computed(() => {
    const mesh = this.mesh();
    return mesh?.state === 'generating' && mesh.started_at
      ? formatElapsed(this.now() - Date.parse(mesh.started_at))
      : null;
  });

  /** How long the stored mesh took to generate; 0 ms is shown too (REQ-ME-030). */
  protected readonly duration = computed(() => {
    const ms = this.mesh()?.duration_ms;
    return ms === null || ms === undefined ? null : formatDuration(ms);
  });

  /** State, sector angle and totals of the mesh in one line (REQ-ME-014). */
  protected readonly status = computed(() => {
    const mesh = this.mesh();
    if (!mesh) {
      return '';
    }
    const label = MESH_STATES[mesh.state] ?? mesh.state;
    if (mesh.state === 'generating') {
      return label;
    }
    const details = [
      mesh.kind === 'sector' && mesh.sector_angle_deg != null
        ? `${mesh.sector_angle_deg}° sector`
        : null,
      mesh.total_elements != null ? `${mesh.total_elements} elements` : null,
      mesh.total_nodes != null ? `${mesh.total_nodes} nodes` : null,
    ].filter(Boolean);
    return details.length > 0 ? `${label}: ${details.join(', ')}` : label;
  });

  /**
   * Names each part with elements below the quality threshold; a warning only, the mesh
   * stays usable (REQ-ME-032).
   */
  protected readonly qualityWarning = computed(() => {
    const poor = (this.mesh()?.parts ?? []).filter((row) => row.quality_below_threshold > 0);
    if (poor.length === 0) {
      return null;
    }
    const names = joinNames(
      poor.map((row) => `${row.part_name || row.part_id} (${row.quality_below_threshold})`),
    );
    return (
      `${names} ${poor.length === 1 ? 'has' : 'have'} elements below the quality threshold. ` +
      'The mesh can still be used; a smaller maximum size may improve it.'
    );
  });

  protected elementTypes(row: MeshPartStats): string {
    return Object.entries(row.element_types)
      .map(([type, count]) => `${type} ${count}`)
      .join(', ');
  }

  constructor() {
    effect((onCleanup) => {
      if (this.mesh()?.state !== 'generating') {
        return;
      }
      this.now.set(Date.now());
      const timer = setInterval(() => this.now.set(Date.now()), 1000);
      onCleanup(() => clearInterval(timer));
    });
  }

  protected canGenerate(): boolean {
    const setup = this.store.setup();
    if (!setup || this.store.readOnly()) {
      return false;
    }
    if (this.mesh()?.state === 'generating') {
      return false;
    }
    return setup.readiness.ready === true;
  }

  /** A refused start says why: e.g. not a body of revolution or over the element limit. */
  protected async generate(): Promise<void> {
    const untilAnalysisReady = this.analysis()?.state !== 'ready';
    this.refused.set(null);
    this.showRefusal(await this.store.startMesh(), untilAnalysisReady);
  }

  protected async removeMesh(): Promise<void> {
    this.refused.set(null);
    this.showRefusal(await this.store.deleteMesh(), false);
  }

  protected async dismissFailure(): Promise<void> {
    this.refused.set(null);
    this.showRefusal(await this.store.dismissMeshFailure(), false);
  }

  private showRefusal(refused: FormErrors | null, untilAnalysisReady: boolean): void {
    const message = refused
      ? [refused.formError, ...Object.values(refused.fieldErrors)].filter(Boolean).join(' ')
      : '';
    this.refused.set(message ? { message, untilAnalysisReady } : null);
  }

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
