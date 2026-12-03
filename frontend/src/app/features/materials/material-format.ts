import type { ApiSchemas } from '../../core/api/api-client';

export type Material = ApiSchemas['MaterialView'];
export type MaterialModel = ApiSchemas['MaterialModel'];
export type ParameterKey =
  'youngs_modulus_mpa' | 'poissons_ratio' | 'c10_mpa' | 'c01_mpa' | 'bulk_modulus_mpa';

export const MODEL_LABELS: Record<MaterialModel, string> = {
  linear_elastic: 'Linear elastic',
  neo_hooke: 'Neo-Hooke',
  mooney_rivlin: 'Mooney-Rivlin',
};

export const MODELS = Object.keys(MODEL_LABELS) as MaterialModel[];

export interface ParameterField {
  key: ParameterKey;
  label: string;
  /** Empty for a value without a unit (REQ-SI-040). */
  unit: string;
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
};

export const DENSITY_UNIT = 'kg/m³';

/** Range in which the hardness estimate may be used (REQ-SI-042). */
export const MIN_SHORE_A = 30;
export const MAX_SHORE_A = 90;

/** The label of a material whose coefficients came from a hardness (REQ-SI-043). */
export function hardnessLabel(shoreA: number): string {
  return `estimated from hardness (${shoreA} Shore A)`;
}
