import type { ApiSchemas } from '../../core/api/api-client';

export type Material = ApiSchemas['MaterialView'];
export type MaterialModel = ApiSchemas['MaterialModel'];
export type ParameterKey =
  | 'youngs_modulus_mpa'
  | 'poissons_ratio'
  | 'c10_mpa'
  | 'c01_mpa'
  | 'c20_mpa'
  | 'c30_mpa'
  | 'bulk_modulus_mpa';

export const MODEL_LABELS: Record<MaterialModel, string> = {
  linear_elastic: 'Linear elastic',
  neo_hooke: 'Neo-Hooke',
  mooney_rivlin: 'Mooney-Rivlin',
  yeoh: 'Yeoh',
};

export const MODELS = Object.keys(MODEL_LABELS) as MaterialModel[];

export interface ParameterField {
  key: ParameterKey;
  label: string;
  /** Empty for a value without a unit (REQ-SI-040). */
  unit: string;
  /** Shown under the input of the dialog, for example how to convert a data-sheet value. */
  hint?: string;
}

const C10: ParameterField = { key: 'c10_mpa', label: 'C10', unit: 'MPa' };
const BULK: ParameterField = { key: 'bulk_modulus_mpa', label: 'Bulk modulus', unit: 'MPa' };

/** The parameters of each model, in the order they are shown (REQ-SI-033). */
export const PARAMETER_FIELDS: Record<MaterialModel, ParameterField[]> = {
  linear_elastic: [
    { key: 'youngs_modulus_mpa', label: 'Young’s modulus', unit: 'MPa' },
    { key: 'poissons_ratio', label: 'Poisson’s ratio', unit: '' },
  ],
  neo_hooke: [C10, BULK],
  mooney_rivlin: [C10, { key: 'c01_mpa', label: 'C01', unit: 'MPa' }, BULK],
  yeoh: [
    C10,
    { key: 'c20_mpa', label: 'C20', unit: 'MPa' },
    { key: 'c30_mpa', label: 'C30', unit: 'MPa' },
    // Data sheets in the Abaqus convention give D1 instead of K (REQ-SI-044).
    { ...BULK, hint: 'From a data sheet with D1: K = 2 / D1.' },
  ],
};

/** Below this many times C10 the bulk modulus of a Yeoh material is unusually low. */
const BULK_MODULUS_LOW_BELOW_TIMES_C10 = 100;

export const STIFFNESS_LOST_WARNING =
  'With these values of C20 and C30 the material loses its stiffness at larger strains, ' +
  'so a simulation may not converge. Check the coefficients.';
export const BULK_MODULUS_LOW_WARNING =
  `The bulk modulus is below ${BULK_MODULUS_LOW_BELOW_TIMES_C10} times C10, which is ` +
  'unusually low for rubber. A data sheet that gives D1 has K = 2 / D1.';

/**
 * The warnings for Yeoh values while they are entered (REQ-SI-108). They repeat the two
 * rules of the API (`warnings` of a material; data-model.md, "Warnings"), which stays the
 * authority. A value that is missing or not valid gives no warning: its field says so.
 */
export function yeohWarnings(values: Partial<Record<ParameterKey, number | null>>): string[] {
  const { c10_mpa: c10, c20_mpa: c20, c30_mpa: c30, bulk_modulus_mpa: bulk } = values;
  const entered = (value: number | null | undefined): value is number =>
    typeof value === 'number' && Number.isFinite(value);
  const warnings: string[] = [];
  if (!entered(c10) || c10 <= 0) {
    return warnings;
  }
  if (entered(c20) && entered(c30) && !(c30 >= 0 && (c20 >= 0 || c20 * c20 < 3 * c10 * c30))) {
    warnings.push(STIFFNESS_LOST_WARNING);
  }
  if (entered(bulk) && bulk > 0 && bulk < BULK_MODULUS_LOW_BELOW_TIMES_C10 * c10) {
    warnings.push(BULK_MODULUS_LOW_WARNING);
  }
  return warnings;
}

export const DENSITY_UNIT = 'kg/m³';

/** Range in which the hardness estimate may be used (REQ-SI-042). */
export const MIN_SHORE_A = 30;
export const MAX_SHORE_A = 90;

/** The label of a material whose coefficients came from a hardness (REQ-SI-043). */
export function hardnessLabel(shoreA: number): string {
  return `estimated from hardness (${shoreA} Shore A)`;
}
