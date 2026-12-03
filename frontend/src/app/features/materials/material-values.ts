import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';
import { DENSITY_UNIT, MaterialModel, PARAMETER_FIELDS } from './material-format';

/** What is shown of a material: a library entry or the copy a part holds. */
export interface MaterialValuesSource {
  model: MaterialModel;
  density_kg_m3: number;
  parameters: object;
}

/** The values of a material, each with its unit (REQ-SI-040). */
@Component({
  selector: 'app-material-values',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <dl>
      @for (row of rows(); track row.label) {
        <div>
          <dt>{{ row.label }}</dt>
          {{ ' ' }}
          <dd>{{ row.value }}{{ row.unit ? ' ' + row.unit : '' }}</dd>
        </div>
      }
    </dl>
  `,
  styles: `
    dl {
      display: flex;
      flex-wrap: wrap;
      gap: var(--app-space-1) var(--app-space-4);
      margin: 0;
    }

    div {
      display: flex;
      gap: var(--app-space-1);
      white-space: nowrap;
    }

    dt {
      color: var(--mat-sys-on-surface-variant);
    }

    dd {
      margin: 0;
      font-variant-numeric: tabular-nums;
    }
  `,
})
export class MaterialValues {
  readonly material = input.required<MaterialValuesSource>();
  /** The library table has its own density column. */
  readonly withDensity = input(true);

  protected readonly rows = computed(() => {
    const material = this.material();
    const values = material.parameters as Record<string, number | undefined>;
    const rows = PARAMETER_FIELDS[material.model].map((field) => ({
      label: field.label,
      value: values[field.key] ?? '–',
      unit: field.unit,
    }));
    return this.withDensity()
      ? [{ label: 'Density', value: material.density_kg_m3, unit: DENSITY_UNIT }, ...rows]
      : rows;
  });
}
