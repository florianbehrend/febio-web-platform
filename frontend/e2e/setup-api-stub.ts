import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { Page, Route } from '@playwright/test';
import { problem } from './helpers';

/**
 * A small in-memory stand-in for the setup and geometry API (spec 003 contracts/openapi.yaml),
 * so the screens can be tested against the production build without a backend. The preview
 * file was written by the backend's own GLB writer from the generated O-ring assembly
 * (`backend/tests/fixtures/geometry/generate.py`), so the viewer loads a real file.
 */
export const SETUP_ID = '11111111-1111-4111-8111-111111111111';
const GEOMETRY_ID = '22222222-2222-4222-8222-222222222222';
const PREVIEW = readFileSync(join(__dirname, 'fixtures', 'preview.glb'));

export const BODY_IDS = [1, 2, 3].map((i) => `bbbbbbbb-0000-4000-8000-00000000000${i}`);
const DIMENSIONS = [
  { x: 21.84, y: 4.48, z: 21.84 },
  { x: 17.29, y: 4.0, z: 17.29 },
  { x: 17.9, y: 1.5, z: 17.9 },
];

interface Material {
  material_id: string;
  name: string;
  model: string;
  density_kg_m3: number;
  parameters: Record<string, number>;
  predefined: boolean;
  estimated_from_shore_a: number | null;
  version: number;
  created_at: string;
  updated_at: string;
}

/** The copy a part holds, with the library version it was taken from. */
interface Assigned {
  copy: Pick<
    Material,
    'name' | 'model' | 'density_kg_m3' | 'parameters' | 'estimated_from_shore_a'
  >;
  sourceId: string;
  sourceVersion: number;
}

export const STEEL_ID = '00000000-0000-4000-8000-000000000001';
const RUBBER_ID = '00000000-0000-4000-8000-000000000002';
const CREATED = '2026-12-03T09:00:00Z';

function predefinedMaterials(): Material[] {
  return [
    {
      material_id: RUBBER_ID,
      name: 'Rubber 50 Shore A',
      model: 'neo_hooke',
      density_kg_m3: 1400,
      parameters: { c10_mpa: 0.409, bulk_modulus_mpa: 81.6 },
      predefined: true,
      estimated_from_shore_a: 50,
      version: 1,
      created_at: CREATED,
      updated_at: CREATED,
    },
    {
      material_id: STEEL_ID,
      name: 'Steel',
      model: 'linear_elastic',
      density_kg_m3: 7850,
      parameters: { youngs_modulus_mpa: 210000, poissons_ratio: 0.3 },
      predefined: true,
      estimated_from_shore_a: null,
      version: 1,
      created_at: CREATED,
      updated_at: CREATED,
    },
  ];
}

/** The hardness estimate of the backend (research R12), to three significant digits. */
function estimate(shoreA: number) {
  const round = (value: number) => Number(value.toPrecision(3));
  const youngs = (0.0981 * (56 + 7.62336 * shoreA)) / (0.137505 * (254 - 2.54 * shoreA));
  const shear = youngs / 3;
  return {
    shore_a: shoreA,
    youngs_modulus_mpa: round(youngs),
    c10_mpa: round(shear / 2),
    bulk_modulus_mpa: round((2 * shear * 1.495) / (3 * (1 - 2 * 0.495))),
  };
}

function validationProblem(field: string, message: string) {
  return {
    status: 422,
    contentType: 'application/problem+json',
    body: JSON.stringify({
      type: 'about:blank',
      title: 'Unprocessable Content',
      status: 422,
      errors: [{ field, message }],
    }),
  };
}

interface Part {
  part_id: string;
  body_id: string;
  name: string;
  source_name: string;
  dimensions_mm: { x: number; y: number; z: number };
  volume_mm3: number;
  max_mesh_size_mm: number;
  held_stiff: boolean;
  assigned?: Assigned;
  fixation?: { x: boolean; y: boolean; z: boolean };
  movement?: { dx_mm: number; dy_mm: number; dz_mm: number };
  force?: { fx_n: number; fy_n: number; fz_n: number };
}

interface Contact {
  contact_id: string;
  part_a_id: string;
  part_b_id: string;
  friction_coefficient: number;
}

const AXES = ['x', 'y', 'z'] as const;

/** Directions that are both fixed and moved, as the backend names them (REQ-SI-054). */
function conflicts(fixation: Part['fixation'], movement: Part['movement']): string {
  const both = AXES.filter((axis) => fixation?.[axis] && movement?.[`d${axis}_mm`]);
  return both.length > 1 ? `${both.slice(0, -1).join(', ')} and ${both.at(-1)}` : (both[0] ?? '');
}

function contactView(contact: Contact) {
  return {
    ...contact,
    warnings:
      contact.friction_coefficient > 1
        ? ['A coefficient of friction above 1 is unusually high. Check that the value is intended.']
        : [],
  };
}

interface State {
  exists: boolean;
  name: string;
  hasGeometry: boolean;
  /** Reads of the setup left until a running import finishes; null when none runs. */
  pollsLeft: number | null;
  pendingFile: string | null;
  failure: string | null;
  filename: string;
  parts: Part[];
  uploads: { filename: string; replace: boolean }[];
  materials: Material[];
  contacts: Contact[];
}

function newParts(): Part[] {
  return ['Assembly', 'Assembly.2', 'Assembly.3'].map((name, i) => ({
    part_id: `aaaaaaaa-0000-4000-8000-00000000000${i + 1}`,
    body_id: BODY_IDS[i],
    name,
    source_name: name,
    dimensions_mm: DIMENSIONS[i],
    volume_mm3: [538.3, 826.1, 91.0][i],
    max_mesh_size_mm: 0.4,
    held_stiff: false,
  }));
}

/** A part as the API shows it: its copy with the state against the library (REQ-SI-039). */
function partView(state: State, part: Part) {
  const { assigned, ...stored } = part;
  const rest = {
    ...stored,
    fixation: part.fixation ?? null,
    movement: part.movement ?? null,
    force: part.force ?? null,
    held_stiff: !!part.fixation || !!part.movement,
  };
  if (!assigned) {
    return { ...rest, material: null };
  }
  const source = state.materials.find((m) => m.material_id === assigned.sourceId);
  const libraryState = !source
    ? 'deleted'
    : source.version > assigned.sourceVersion
      ? 'changed'
      : 'current';
  return {
    ...rest,
    material: {
      ...assigned.copy,
      source_material_id: assigned.sourceId,
      library_state: libraryState,
    },
  };
}

function detail(state: State) {
  const now = '2026-12-03T10:05:00Z';
  return {
    setup_id: SETUP_ID,
    name: state.name,
    geometry: state.hasGeometry
      ? {
          geometry_id: GEOMETRY_ID,
          original_filename: state.filename,
          format: 'step',
          size_bytes: 120000,
          uploaded_at: now,
          preview_url: `/api/v1/geometries/${GEOMETRY_ID}/preview`,
        }
      : null,
    geometry_import:
      state.pollsLeft !== null || state.failure !== null
        ? {
            geometry_id: '33333333-3333-4333-8333-333333333333',
            original_filename: state.pendingFile,
            format: 'step',
            uploaded_at: now,
            status: state.failure !== null ? 'failed' : 'processing',
            error_message: state.failure,
            job_id: null,
          }
        : null,
    parts: state.hasGeometry ? state.parts.map((part) => partView(state, part)) : [],
    contacts: state.hasGeometry ? state.contacts.map(contactView) : [],
    readiness: state.hasGeometry
      ? { ready: true, findings: [] }
      : {
          ready: false,
          findings: [
            {
              code: 'geometry_missing',
              severity: 'blocking',
              step: 'geometry',
              message: 'Upload a geometry file.',
            },
          ],
        },
    created_at: '2026-12-03T10:00:00Z',
    updated_at: now,
  };
}

function summary(state: State) {
  return {
    setup_id: SETUP_ID,
    name: state.name,
    part_count: state.hasGeometry ? state.parts.length : 0,
    ready: state.hasGeometry,
    geometry_filename: state.hasGeometry ? state.filename : null,
    created_at: '2026-12-03T10:00:00Z',
    updated_at: '2026-12-03T10:05:00Z',
  };
}

/** The file name of a multipart upload, read from the raw request body. */
function uploadedFilename(route: Route): string {
  const body = route.request().postDataBuffer()?.toString('latin1') ?? '';
  return /filename="([^"]*)"/.exec(body)?.[1] ?? '';
}

export interface SetupApiStub {
  state: State;
}

/** Route all setup and geometry calls of `page` to the in-memory state. */
export async function stubSetupApi(
  page: Page,
  initial: Partial<State> = {},
): Promise<SetupApiStub> {
  const state: State = {
    exists: false,
    name: '',
    hasGeometry: false,
    pollsLeft: null,
    pendingFile: null,
    failure: null,
    filename: '',
    parts: newParts(),
    uploads: [],
    materials: predefinedMaterials(),
    contacts: [],
    ...initial,
  };

  await page.route('**/api/v1/geometries/*/preview', (route) =>
    route.fulfill({ contentType: 'model/gltf-binary', body: PREVIEW }),
  );

  await page.route('**/api/v1/setups', (route) => {
    if (route.request().method() === 'POST') {
      const name = String(route.request().postDataJSON().name ?? '').trim();
      Object.assign(state, { exists: true, name });
      return route.fulfill({ status: 201, json: detail(state) });
    }
    return route.fulfill({ json: state.exists ? [summary(state)] : [] });
  });

  // Any other setup does not exist. Registered first: later routes take precedence.
  await page.route('**/api/v1/setups/*', (route) =>
    route.fulfill(problem(404, 'Not Found', 'The setup does not exist.')),
  );

  await page.route(`**/api/v1/setups/${SETUP_ID}`, (route) => {
    const method = route.request().method();
    if (!state.exists) {
      return route.fulfill(problem(404, 'Not Found', `Setup ${SETUP_ID} does not exist.`));
    }
    if (method === 'DELETE') {
      state.exists = false;
      return route.fulfill({ status: 204 });
    }
    if (method === 'PATCH') {
      state.name = String(route.request().postDataJSON().name).trim();
    } else if (state.pollsLeft !== null) {
      state.pollsLeft -= 1;
      if (state.pollsLeft <= 0) {
        // The import finished: the new geometry replaces the old one and its parts.
        Object.assign(state, {
          pollsLeft: null,
          hasGeometry: true,
          filename: state.pendingFile,
          parts: newParts(),
        });
      }
    }
    return route.fulfill({ json: detail(state) });
  });

  await page.route(`**/api/v1/setups/${SETUP_ID}/geometry**`, (route) => {
    const filename = uploadedFilename(route);
    const replace = new URL(route.request().url()).searchParams.get('replace') === 'true';
    state.uploads.push({ filename, replace });
    if (filename.endsWith('.x_t')) {
      return route.fulfill(
        problem(
          415,
          'Unsupported Media Type',
          'Parasolid files (.x_t) are not supported. Use STEP (.stp, .step) or IGES (.igs, .iges).',
        ),
      );
    }
    if (filename.startsWith('not_step')) {
      return route.fulfill(
        problem(
          415,
          'Unsupported Media Type',
          'The file is not a readable STEP file. Export the model again and upload it.',
        ),
      );
    }
    if (state.hasGeometry && !replace) {
      return route.fulfill(problem(409, 'Conflict', 'The setup already has a geometry.'));
    }
    Object.assign(state, { pollsLeft: 2, pendingFile: filename, failure: null });
    return route.fulfill({ status: 202, json: detail(state) });
  });

  await page.route(`**/api/v1/setups/${SETUP_ID}/parts/*`, (route) => {
    const partId = route.request().url().split('/').pop();
    const part = state.parts.find((p) => p.part_id === partId);
    const name = String(route.request().postDataJSON().name).trim();
    if (!part) {
      return route.fulfill(problem(404, 'Not Found', 'The part does not exist.'));
    }
    if (state.parts.some((p) => p !== part && p.name.toLowerCase() === name.toLowerCase())) {
      return route.fulfill({
        status: 422,
        contentType: 'application/problem+json',
        body: JSON.stringify({
          type: 'about:blank',
          title: 'Unprocessable Content',
          status: 422,
          errors: [{ field: 'body.name', message: `Another part is already named "${name}".` }],
        }),
      });
    }
    part.name = name;
    return route.fulfill({ json: partView(state, part) });
  });

  await page.route(`**/api/v1/setups/${SETUP_ID}/parts/*/material`, (route) => {
    const partId = route.request().url().split('/').at(-2);
    const part = state.parts.find((p) => p.part_id === partId);
    if (!part) {
      return route.fulfill(problem(404, 'Not Found', 'The part does not exist.'));
    }
    if (route.request().method() === 'DELETE') {
      delete part.assigned;
      return route.fulfill({ json: partView(state, part) });
    }
    const materialId = String(route.request().postDataJSON().material_id);
    const material = state.materials.find((m) => m.material_id === materialId);
    if (!material) {
      return route.fulfill(
        validationProblem('body.material_id', 'This material is not in the library.'),
      );
    }
    part.assigned = {
      copy: {
        name: material.name,
        model: material.model,
        density_kg_m3: material.density_kg_m3,
        parameters: { ...material.parameters },
        estimated_from_shore_a: material.estimated_from_shore_a,
      },
      sourceId: material.material_id,
      sourceVersion: material.version,
    };
    return route.fulfill({ json: partView(state, part) });
  });

  // ---- Loads of a part: one fixation, movement and force each ----

  await page.route(`**/api/v1/setups/${SETUP_ID}/parts/*/{fixation,movement,force}`, (route) => {
    const [partId, kind] = route.request().url().split('/').slice(-2) as [
      string,
      'fixation' | 'movement' | 'force',
    ];
    const part = state.parts.find((p) => p.part_id === partId);
    if (!part) {
      return route.fulfill(problem(404, 'Not Found', 'The part does not exist.'));
    }
    if (route.request().method() === 'DELETE') {
      delete part[kind];
      return route.fulfill({ json: partView(state, part) });
    }
    const body = route.request().postDataJSON();
    if (kind === 'fixation') {
      const both = conflicts(body, part.movement);
      if (both) {
        const those = both.length > 1 ? 'those directions' : 'that direction';
        return route.fulfill(
          problem(
            409,
            'Conflict',
            `The part has a prescribed movement in ${both}. It cannot be fixed in ${those}.`,
          ),
        );
      }
      part.fixation = body;
    } else if (kind === 'movement') {
      const both = conflicts(part.fixation, body);
      if (both) {
        const those = both.length > 1 ? 'those directions' : 'that direction';
        return route.fulfill(
          problem(
            409,
            'Conflict',
            `The part is fixed in ${both}. It cannot have a prescribed movement in ${those}.`,
          ),
        );
      }
      part.movement = body;
    } else {
      part.force = body;
    }
    return route.fulfill({ json: partView(state, part) });
  });

  // ---- Contacts: one per pair of parts ----

  let contactsCreated = 0;
  await page.route(`**/api/v1/setups/${SETUP_ID}/contacts`, (route) => {
    const body = route.request().postDataJSON();
    const [a, b] = [String(body.part_a_id), String(body.part_b_id)].sort();
    if (state.contacts.some((c) => c.part_a_id === a && c.part_b_id === b)) {
      return route.fulfill(
        problem(
          409,
          'Conflict',
          'These two parts already have a contact. Change its friction instead.',
        ),
      );
    }
    contactsCreated += 1;
    const contact: Contact = {
      contact_id: `cccccccc-0000-4000-8000-00000000000${contactsCreated}`,
      part_a_id: a,
      part_b_id: b,
      friction_coefficient: Number(body.friction_coefficient),
    };
    state.contacts.push(contact);
    return route.fulfill({ status: 201, json: contactView(contact) });
  });

  await page.route(`**/api/v1/setups/${SETUP_ID}/contacts/*`, (route) => {
    const contact = state.contacts.find(
      (c) => c.contact_id === route.request().url().split('/').pop(),
    );
    if (!contact) {
      return route.fulfill(problem(404, 'Not Found', 'The contact does not exist.'));
    }
    if (route.request().method() === 'DELETE') {
      state.contacts = state.contacts.filter((c) => c !== contact);
      return route.fulfill({ status: 204 });
    }
    contact.friction_coefficient = Number(route.request().postDataJSON().friction_coefficient);
    return route.fulfill({ json: contactView(contact) });
  });

  // ---- Material library: predefined first, then by name ----

  const nameTaken = (name: string, except?: Material) =>
    state.materials.some((m) => m !== except && m.name.toLowerCase() === name.toLowerCase());
  const sorted = () =>
    [...state.materials].sort(
      (a, b) =>
        Number(b.predefined) - Number(a.predefined) ||
        a.name.toLowerCase().localeCompare(b.name.toLowerCase()),
    );
  let created = 0;

  await page.route('**/api/v1/materials', (route) => {
    if (route.request().method() !== 'POST') {
      return route.fulfill({ json: sorted() });
    }
    const body = route.request().postDataJSON();
    if (nameTaken(body.name)) {
      return route.fulfill(problem(409, 'Conflict', 'Another material already has this name.'));
    }
    created += 1;
    const material: Material = {
      ...body,
      material_id: `cccccccc-0000-4000-8000-00000000000${created}`,
      predefined: false,
      version: 1,
      created_at: CREATED,
      updated_at: CREATED,
    };
    state.materials.push(material);
    return route.fulfill({ status: 201, json: material });
  });

  await page.route('**/api/v1/materials/*', (route) => {
    const materialId = route.request().url().split('/').pop();
    const material = state.materials.find((m) => m.material_id === materialId);
    const method = route.request().method();
    if (!material) {
      return route.fulfill(problem(404, 'Not Found', 'The material does not exist.'));
    }
    if (method !== 'GET' && material.predefined) {
      return route.fulfill(
        problem(403, 'Forbidden', 'Predefined materials cannot be changed or deleted.'),
      );
    }
    if (method === 'DELETE') {
      state.materials = state.materials.filter((m) => m !== material);
      return route.fulfill({ status: 204 });
    }
    if (method === 'PUT') {
      const body = route.request().postDataJSON();
      if (nameTaken(body.name, material)) {
        return route.fulfill(problem(409, 'Conflict', 'Another material already has this name.'));
      }
      Object.assign(material, body, { version: material.version + 1 });
    }
    return route.fulfill({ json: material });
  });

  await page.route('**/api/v1/materials/*/copy', (route) => {
    const source = state.materials.find(
      (m) => m.material_id === route.request().url().split('/').at(-2),
    );
    if (!source) {
      return route.fulfill(problem(404, 'Not Found', 'The material does not exist.'));
    }
    created += 1;
    const copy: Material = {
      ...source,
      material_id: `cccccccc-0000-4000-8000-00000000000${created}`,
      name: `${source.name} copy`,
      predefined: false,
      version: 1,
    };
    state.materials.push(copy);
    return route.fulfill({ status: 201, json: copy });
  });

  // Registered after "materials/*", so the fixed path is not read as an ID.
  await page.route('**/api/v1/materials/estimate-from-hardness', (route) => {
    const shoreA = Number(route.request().postDataJSON().shore_a);
    return shoreA >= 30 && shoreA <= 90
      ? route.fulfill({ json: estimate(shoreA) })
      : route.fulfill(validationProblem('body.shore_a', 'Enter a Shore A hardness from 30 to 90.'));
  });

  return { state };
}
