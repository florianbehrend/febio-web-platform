import type { ApiSchemas } from '../../../core/api/api-client';

/** Materials as the backend returns them, for unit tests of the material screens. */
type Material = ApiSchemas['MaterialView'];

export const STEEL: Material = {
  material_id: '00000000-0000-4000-8000-000000000001',
  name: 'Steel',
  model: 'linear_elastic',
  density_kg_m3: 7850,
  parameters: { youngs_modulus_mpa: 210000, poissons_ratio: 0.3 },
  predefined: true,
  estimated_from_shore_a: null,
  version: 1,
  created_at: '2026-12-03T09:00:00Z',
  updated_at: '2026-12-03T09:00:00Z',
};

export const RUBBER: Material = {
  ...STEEL,
  material_id: '00000000-0000-4000-8000-000000000002',
  name: 'Rubber 50 Shore A',
  model: 'neo_hooke',
  density_kg_m3: 1400,
  parameters: { c10_mpa: 0.409, bulk_modulus_mpa: 81.6 },
  estimated_from_shore_a: 50,
};

export const NBR: Material = {
  ...STEEL,
  material_id: 'cccccccc-0000-4000-8000-000000000001',
  name: 'NBR 70',
  model: 'neo_hooke',
  density_kg_m3: 1250,
  parameters: { c10_mpa: 0.92, bulk_modulus_mpa: 183 },
  predefined: false,
};

export const EPDM: Material = {
  ...NBR,
  material_id: 'cccccccc-0000-4000-8000-000000000002',
  name: 'EPDM',
  model: 'mooney_rivlin',
  density_kg_m3: 1150,
  parameters: { c10_mpa: 0.3, c01_mpa: 0.08, bulk_modulus_mpa: 76 },
};

/** A 422 body as the backend sends it. */
export function validationProblem(errors: { field: string; message: string }[]) {
  return { type: 'about:blank', title: 'Unprocessable Content', status: 422, errors };
}
