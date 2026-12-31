import type { ApiSchemas } from '../../../core/api/api-client';

/**
 * Materials as the backend returns them, for unit tests of the material screens. The
 * signed-in user is Bert: NBR 70 and EPDM are his, ANNAS is Anna's, OLD has no owner, and
 * the predefined ones have no owner either (spec 006).
 */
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
  last_changed_by: null,
  last_changed_by_me: false,
  last_changed_at: '2026-12-03T09:00:00Z',
  owner_display_name: null,
  owner_is_active: null,
  may_change: false,
  warnings: [],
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
  owner_display_name: 'Bert Example',
  last_changed_by: 'Bert Example',
  owner_is_active: true,
  may_change: true,
};

export const EPDM: Material = {
  ...NBR,
  material_id: 'cccccccc-0000-4000-8000-000000000002',
  name: 'EPDM',
  model: 'mooney_rivlin',
  density_kg_m3: 1150,
  parameters: { c10_mpa: 0.3, c01_mpa: 0.08, bulk_modulus_mpa: 76 },
};

/** A material of a colleague: Bert may read and copy it, not change it. */
export const ANNAS: Material = {
  ...NBR,
  material_id: 'cccccccc-0000-4000-8000-000000000003',
  name: 'FKM 80',
  owner_display_name: 'Anna Example',
  may_change: false,
};

/** A material from before spec 006 that nobody owns yet. */
export const OLD: Material = {
  ...NBR,
  material_id: 'cccccccc-0000-4000-8000-000000000004',
  name: 'Old silicone',
  owner_display_name: null,
  owner_is_active: null,
  may_change: false,
};

/** A 403 body as the backend sends it to someone who does not own the material. */
export const NOT_OWNER_PROBLEM = {
  type: 'about:blank',
  title: 'Forbidden',
  status: 403,
  detail: 'Only the owner of this material can change it. Copy it to make your own version.',
};

/** A 422 body as the backend sends it. */
export function validationProblem(errors: { field: string; message: string }[]) {
  return { type: 'about:blank', title: 'Unprocessable Content', status: 422, errors };
}
