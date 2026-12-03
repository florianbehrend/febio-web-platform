import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { MatCheckboxChange, MatCheckboxModule } from '@angular/material/checkbox';
import type { ApiSchemas } from '../../../core/api/api-client';
import { FormErrors } from '../../../core/api/problem';
import { Part, SetupStore } from '../setup.store';
import { HeldStiffChip } from './held-stiff-chip';
import { Vector, VectorInput } from './vector-input';

type Direction = 'x' | 'y' | 'z';
type Kind = 'fixation' | 'movement' | 'force';
const DIRECTIONS: Direction[] = ['x', 'y', 'z'];

/** "x", "x and z", "x, y and z". */
function listed(names: string[]): string {
  return names.length > 1 ? `${names.slice(0, -1).join(', ')} and ${names.at(-1)}` : names[0];
}

/**
 * Step 3 of a setup: per part what holds it, what moves it and what pushes it
 * (contracts/ui-screens.md; REQ-SI-050 to REQ-SI-059). Each group of fields is saved on its
 * own; a refusal by the server is shown at the group it belongs to.
 */
@Component({
  selector: 'app-loads-step',
  imports: [MatCheckboxModule, HeldStiffChip, VectorInput],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './loads-step.html',
  styleUrl: './loads-step.scss',
})
export class LoadsStep {
  protected readonly store = inject(SetupStore);
  protected readonly directions = DIRECTIONS;
  /** Why the last change was refused, by part ID and kind of load. */
  protected readonly errors = signal<Record<string, string>>({});

  protected error(part: Part, kind: Kind): string {
    return this.errors()[`${part.part_id}:${kind}`] ?? '';
  }

  protected fixedIn(part: Part): string {
    const fixed = DIRECTIONS.filter((d) => part.fixation?.[d]);
    return fixed.length ? `Fixed in ${listed(fixed)}` : 'Not fixed';
  }

  protected movement(part: Part): Vector | null {
    const m = part.movement;
    return m ? { x: m.dx_mm, y: m.dy_mm, z: m.dz_mm } : null;
  }

  protected force(part: Part): Vector | null {
    const f = part.force;
    return f ? { x: f.fx_n, y: f.fy_n, z: f.fz_n } : null;
  }

  /** Check or uncheck one direction; without any direction the fixation is removed. */
  protected async fix(part: Part, direction: Direction, change: MatCheckboxChange): Promise<void> {
    const current = part.fixation ?? { x: false, y: false, z: false };
    const next: ApiSchemas['Fixation'] = { ...current, [direction]: change.checked };
    const errors =
      next.x || next.y || next.z
        ? await this.store.setFixation(part.part_id, next)
        : await this.store.removeFixation(part.part_id);
    this.show(part, 'fixation', errors);
    if (errors) {
      // After a refusal the checkbox shows what the part really has. The native input is
      // set as well: the browser checked it, and change detection may not have seen that.
      change.source.checked = current[direction];
      change.source._inputElement.nativeElement.checked = current[direction];
    }
  }

  protected async setMovement(part: Part, v: Vector): Promise<void> {
    const body = { dx_mm: v.x, dy_mm: v.y, dz_mm: v.z };
    this.show(part, 'movement', await this.store.setMovement(part.part_id, body));
  }

  protected async removeMovement(part: Part): Promise<void> {
    this.show(part, 'movement', await this.store.removeMovement(part.part_id));
  }

  protected async setForce(part: Part, v: Vector): Promise<void> {
    const body = { fx_n: v.x, fy_n: v.y, fz_n: v.z };
    this.show(part, 'force', await this.store.setForce(part.part_id, body));
  }

  protected async removeForce(part: Part): Promise<void> {
    this.show(part, 'force', await this.store.removeForce(part.part_id));
  }

  private show(part: Part, kind: Kind, errors: FormErrors | null): void {
    const message = errors
      ? [errors.formError, ...Object.values(errors.fieldErrors)].filter(Boolean).join(' ')
      : '';
    const key = `${part.part_id}:${kind}`;
    this.errors.update((all) => {
      const next = { ...all };
      if (message) {
        next[key] = message;
      } else {
        delete next[key];
      }
      return next;
    });
  }
}
