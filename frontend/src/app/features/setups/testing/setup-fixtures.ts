import type { ApiSchemas } from '../../../core/api/api-client';

/** Setup bodies as the backend returns them, for unit tests of the setup screens. */
export const SETUP_ID = '11111111-1111-4111-8111-111111111111';
export const GEOMETRY_ID = '22222222-2222-4222-8222-222222222222';
export const PENDING_ID = '33333333-3333-4333-8333-333333333333';

type Part = ApiSchemas['PartView'];
type Setup = ApiSchemas['SetupDetail'];

export function part(index: number, name: string): Part {
  return {
    part_id: `aaaaaaaa-0000-4000-8000-00000000000${index}`,
    body_id: `bbbbbbbb-0000-4000-8000-00000000000${index}`,
    name,
    source_name: name,
    dimensions_mm: { x: 21.84, y: 4.48, z: 21.84 },
    volume_mm3: 538.3,
    max_mesh_size_mm: 0.45,
    held_stiff: false,
  };
}

export const PARTS: Part[] = [part(1, 'Assembly'), part(2, 'Assembly.2'), part(3, 'Assembly.3')];

const MISSING: Setup['readiness'] = {
  ready: false,
  findings: [
    {
      code: 'geometry_missing',
      severity: 'blocking',
      step: 'geometry',
      message: 'Upload a geometry file.',
    },
  ],
};

export function emptySetup(overrides: Partial<Setup> = {}): Setup {
  return {
    setup_id: SETUP_ID,
    name: 'O-ring seal',
    geometry: null,
    geometry_import: null,
    parts: [],
    contacts: [],
    readiness: MISSING,
    created_at: '2026-12-03T10:00:00Z',
    updated_at: '2026-12-03T10:00:00Z',
    version: 1,
    last_changed_by: 'Anna Example',
    last_changed_at: '2026-12-03T10:00:00Z',
    owner_display_name: 'Anna Example',
    owner_is_active: true,
    owned_by_me: true,
    may_change: true,
    may_delete: true,
    may_share: true,
    shared_with: [],
    ...overrides,
  };
}

/** The body of a 412 answer: Bert changed the setup in the meantime (REQ-GR-053). */
export const STALE_PROBLEM: ApiSchemas['PreconditionFailedProblem'] = {
  type: 'about:blank',
  title: 'Precondition Failed',
  status: 412,
  detail: 'The item was changed in the meantime. Your change was not saved.',
  current_version: 8,
  last_changed_by: 'Bert Example',
  last_changed_at: '2026-12-03T14:02:00Z',
  last_changed_by_me: false,
  last_change_source: 'request',
};

export function pendingImport(
  status: ApiSchemas['ImportStatus'],
  errorMessage: string | null = null,
): ApiSchemas['GeometryImport'] {
  return {
    geometry_id: PENDING_ID,
    original_filename: 'seal.step',
    format: 'step',
    uploaded_at: '2026-12-03T10:05:00Z',
    status,
    error_message: errorMessage,
    job_id: null,
  };
}

export function processingSetup(): Setup {
  return emptySetup({ geometry_import: pendingImport('processing') });
}

export function readySetup(overrides: Partial<Setup> = {}): Setup {
  return emptySetup({
    geometry: {
      geometry_id: GEOMETRY_ID,
      original_filename: 'seal.step',
      format: 'step',
      size_bytes: 120_000,
      uploaded_at: '2026-12-03T10:05:00Z',
      preview_url: `/api/v1/geometries/${GEOMETRY_ID}/preview`,
    },
    parts: PARTS,
    readiness: { ready: true, findings: [] },
    ...overrides,
  });
}

/** A ready setup of another user, as Bert sees Anna's setup (spec 006, REQ-OW-033). */
export function othersSetup(overrides: Partial<Setup> = {}): Setup {
  return readySetup({ ...NOT_MINE, may_change: false, ...overrides });
}

/** What only the owner of a setup may do (REQ-GR-031, REQ-GR-032). */
export const NOT_MINE = { owned_by_me: false, may_delete: false, may_share: false };

export const O_RING_TEAM = { id: '99999999-0000-4000-8000-000000000001', name: 'O-ring team' };
export const MATERIALS_TEAM = {
  id: '99999999-0000-4000-8000-000000000002',
  name: 'Materials team',
};
