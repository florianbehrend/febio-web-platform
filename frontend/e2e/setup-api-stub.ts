import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { Page, Route } from '@playwright/test';
import { ANNA, problem } from './helpers';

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
  last_changed_by: string | null;
  last_changed_at: string;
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
      last_changed_by: null,
      last_changed_at: CREATED,
      owner_display_name: null,
      may_change: false,
      warnings: [],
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
      last_changed_by: null,
      last_changed_at: CREATED,
      owner_display_name: null,
      may_change: false,
      warnings: [],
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

/** Mesh view stub (spec 009). */
export interface MeshStub {
  state: string;
  kind?: string | null;
  sector_angle_deg?: number | null;
  total_elements?: number | null;
  total_nodes?: number | null;
  preview_available: boolean;
  may_change: boolean;
  out_of_date_reason?: string | null;
  failure_detail?: string | null;
  parts: unknown[];
}

interface State {
  setupId: string;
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
  /** Display name of the owner; null for a setup without an owner (spec 006). */
  owner: string | null;
  /** The signed-in user owns the setup and may change it (REQ-OW-014). */
  mine: boolean;
  /** Current mesh, if any (spec 009). */
  mesh: MeshStub | null;
  /** When set, a mesh start is refused with this reason (REQ-ME-013). */
  meshRefusal: string | null;
  /** The version a change has to name, and the last change (spec 011, REQ-GR-050 to 053). */
  version: number;
  lastChangedBy: string | null;
  lastChangedAt: string;
  lastChangeSource: 'request' | 'processing';
  /** The history, newest first; the tests write it (spec 014). */
  history: HistoryEntryStub[];
  /** The histories of the user materials by ID, newest first (spec 014, User Story 3). */
  materialHistory: Record<string, HistoryEntryStub[]>;
}

/** An entry as `listSetupHistory` and `listMaterialHistory` return it (spec 014 contracts/rest-api.md). */
export interface HistoryEntryStub {
  version: number;
  kind: string;
  source: string;
  changed_by: string | null;
  changed_by_deactivated: boolean;
  changed_by_me: boolean;
  changed_at: string;
  changes: {
    field: string;
    subject: Record<string, string>;
    old: unknown;
    new: unknown;
    unit: string | null;
  }[];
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

interface Finding {
  code: string;
  severity: 'blocking' | 'warning';
  step: string;
  message: string;
  part_id: string | null;
}

/** The readiness rules of the backend (`simulation_setup/internal/readiness.py`). */
function readiness(state: State): { ready: boolean; findings: Finding[] } {
  const findings: Finding[] = [];
  const add = (
    severity: Finding['severity'],
    code: string,
    step: string,
    message: string,
    part?: Part,
  ) => findings.push({ code, severity, step, message, part_id: part?.part_id ?? null });
  if (!state.hasGeometry) {
    add('blocking', 'geometry_missing', 'geometry', 'Upload a geometry file.');
    return { ready: false, findings };
  }
  if (state.pollsLeft !== null && state.failure === null) {
    add(
      'blocking',
      'geometry_processing',
      'geometry',
      `${state.pendingFile} is still being processed. The parts may change when it is finished.`,
    );
  }
  const { parts, contacts } = state;
  const heldStiff = (part: Part) => !!part.fixation || !!part.movement;
  for (const part of parts.filter((p) => !p.assigned)) {
    add('blocking', 'material_missing', 'materials', `${part.name} has no material.`, part);
  }
  if (!parts.some((p) => p.fixation)) {
    add(
      'blocking',
      'fixation_missing',
      'loads',
      'No part is fixed. Fix at least one part in at least one direction.',
    );
  }
  if (!parts.some((p) => p.movement || p.force)) {
    add(
      'blocking',
      'drive_missing',
      'loads',
      'Nothing moves or loads the model. Give at least one part a movement or a force.',
    );
  }
  if (parts.length > 0 && parts.every(heldStiff)) {
    add(
      'blocking',
      'no_deformable_part',
      'loads',
      'Every part is held stiff, so nothing can deform. Leave at least one part without a fixation and without a movement.',
    );
  }
  if (parts.length > 1 && contacts.length === 0) {
    add(
      'warning',
      'contacts_missing',
      'interactions',
      'No contact is defined. Parts without a contact pass through each other in the simulation.',
    );
  }
  const inContact = new Set(contacts.flatMap((c) => [c.part_a_id, c.part_b_id]));
  for (const part of parts) {
    if (!part.fixation && !part.movement && !part.force && !inContact.has(part.part_id)) {
      add(
        'warning',
        'part_unused',
        'loads',
        `${part.name} has no fixation, movement, force or contact.`,
        part,
      );
    }
  }
  for (const part of parts) {
    if (heldStiff(part) && part.assigned && part.assigned.copy.model !== 'linear_elastic') {
      add(
        'warning',
        'rubber_held_stiff',
        'loads',
        `${part.name} has a rubber material but is held stiff, so it will not deform.`,
        part,
      );
    }
  }
  const name = (partId: string) => parts.find((p) => p.part_id === partId)?.name ?? 'a part';
  for (const contact of contacts.filter((c) => c.friction_coefficient > 1)) {
    add(
      'warning',
      'friction_high',
      'interactions',
      `The contact between ${name(contact.part_a_id)} and ${name(contact.part_b_id)} has a coefficient of friction of ${contact.friction_coefficient}, which is unusually high.`,
    );
  }
  for (const part of parts) {
    if (Math.max(...Object.values(part.dimensions_mm)) < 0.01) {
      add(
        'warning',
        'part_below_min_mesh_size',
        'mesh',
        `${part.name} is smaller than 0.01 mm, the smallest mesh size, so its mesh size is larger than the part. Check that it belongs to the model.`,
        part,
      );
    }
  }
  return { ready: findings.every((f) => f.severity !== 'blocking'), findings };
}

function detail(state: State) {
  const now = '2026-12-03T10:05:00Z';
  return {
    setup_id: state.setupId,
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
    readiness: readiness(state),
    // Revolution analysis of the geometry (REQ-ME-016); the stubbed geometry is analysed.
    geometry_analysis: state.hasGeometry ? { state: 'ready', failure_detail: null } : null,
    mesh: state.mesh,
    created_at: '2026-12-03T10:00:00Z',
    updated_at: now,
    ...lastChange(state),
    ...ownership(state),
  };
}

function lastChange(state: State) {
  return {
    version: state.version,
    last_changed_by: state.lastChangedBy,
    last_changed_at: state.lastChangedAt,
  };
}

/** What someone else, or the user elsewhere, did to the setup in the meantime. */
export function changedInTheMeantime(
  state: State,
  by: string,
  at: string,
  changes: HistoryEntryStub['changes'] = [],
): void {
  Object.assign(state, {
    version: state.version + 1,
    lastChangedBy: by,
    lastChangedAt: at,
    lastChangeSource: 'request',
  });
  state.history.unshift(
    historyEntry({ version: state.version, changed_by: by, changed_at: at, changes }),
  );
}

export function historyEntry(entry: Partial<HistoryEntryStub>): HistoryEntryStub {
  return {
    version: 1,
    kind: 'changed',
    source: 'request',
    changed_by: ANNA.display_name,
    changed_by_deactivated: false,
    changed_by_me: false,
    changed_at: CREATED,
    changes: [],
    ...entry,
  };
}

function changesAfter(history: HistoryEntryStub[], version: number): HistoryEntryStub[] {
  return history.filter((entry) => entry.version > version);
}

/** Two entries a page, so that a short history has older ones (REQ-CH-072). */
function historyPage(route: Route, history: HistoryEntryStub[]) {
  const query = new URL(route.request().url()).searchParams;
  const entries = changesAfter(history, Number(query.get('after_version') ?? 0));
  const from = Number(query.get('cursor') ?? 0);
  const next = from + 2;
  return route.fulfill({
    json: {
      entries: entries.slice(from, next),
      next_cursor: next < entries.length ? String(next) : null,
    },
  });
}

/** The answer to a change that names no version, or an old one; null when it may go on. */
function versionProblem(
  route: Route,
  item: {
    version: number;
    by: string | null;
    at: string;
    source: string;
    history?: HistoryEntryStub[];
  },
  viewer: string,
) {
  const named = route.request().headers()['if-match'];
  if (named === undefined) {
    return problem(428, 'Precondition Required', 'Send the version of the item in If-Match.');
  }
  if (named === `"${item.version}"`) {
    return null;
  }
  return {
    status: 412,
    contentType: 'application/problem+json',
    body: JSON.stringify({
      type: 'about:blank',
      title: 'Precondition Failed',
      status: 412,
      detail: 'The item was changed in the meantime. Your change was not saved.',
      current_version: item.version,
      last_changed_by: item.by,
      last_changed_at: item.at,
      last_changed_by_me: item.by === viewer,
      last_change_source: item.source,
      changes_since: changesAfter(item.history ?? [], Number(named.replaceAll('"', ''))).length,
    }),
  };
}

function ownership(state: State) {
  return { owner_display_name: state.owner, may_change: state.mine && state.owner !== null };
}

function summary(state: State) {
  return {
    setup_id: state.setupId,
    name: state.name,
    part_count: state.hasGeometry ? state.parts.length : 0,
    ready: readiness(state).ready,
    geometry_filename: state.hasGeometry ? state.filename : null,
    created_at: '2026-12-03T10:00:00Z',
    updated_at: '2026-12-03T10:05:00Z',
    ...lastChange(state),
    ...ownership(state),
  };
}

/** The file name of a multipart upload, read from the raw request body. */
function uploadedFilename(route: Route): string {
  const body = route.request().postDataBuffer()?.toString('latin1') ?? '';
  return /filename="([^"]*)"/.exec(body)?.[1] ?? '';
}

/**
 * The O-ring reference case as it is stored after entry (spec 003 data-model.md,
 * "Reference case as data"), for tests that start from a complete setup.
 */
export function referenceCase(friction = 0.05): Partial<State> {
  const [rubber, steel] = predefinedMaterials();
  const assigned = (material: Material): Assigned => ({
    copy: {
      name: material.name,
      model: material.model,
      density_kg_m3: material.density_kg_m3,
      parameters: { ...material.parameters },
      estimated_from_shore_a: material.estimated_from_shore_a,
    },
    sourceId: material.material_id,
    sourceVersion: material.version,
  });
  const [housing, seating, ring] = newParts();
  const contact = (index: number, other: Part): Contact => ({
    contact_id: `dddddddd-0000-4000-8000-00000000000${index}`,
    part_a_id: other.part_id,
    part_b_id: ring.part_id,
    friction_coefficient: friction,
  });
  return {
    exists: true,
    name: 'O-ring reference',
    hasGeometry: true,
    filename: 'assembly.step',
    parts: [
      {
        ...housing,
        name: 'Housing',
        max_mesh_size_mm: 0.4,
        assigned: assigned(steel),
        movement: { dx_mm: 0, dy_mm: -4, dz_mm: 0 },
      },
      {
        ...seating,
        name: 'Seating',
        max_mesh_size_mm: 1,
        assigned: assigned(steel),
        fixation: { x: true, y: true, z: true },
      },
      { ...ring, name: 'O-Ring', max_mesh_size_mm: 0.1, assigned: assigned(rubber) },
    ],
    contacts: [contact(1, housing), contact(2, seating)],
  };
}

export interface SetupApiStub {
  /** The setup with the ID `SETUP_ID`. */
  state: State;
  /** Every setup by ID: the one above and its copies (REQ-SI-006). */
  setups: Map<string, State>;
}

/** Route all setup and geometry calls of `page` to the in-memory state. */
export async function stubSetupApi(
  page: Page,
  initial: Partial<State> = {},
  /** Display name of the signed-in user, who owns what they create or duplicate. */
  viewer: string = ANNA.display_name,
): Promise<SetupApiStub> {
  const state: State = {
    setupId: SETUP_ID,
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
    owner: viewer,
    mine: true,
    mesh: null,
    meshRefusal: null,
    version: 1,
    lastChangedBy: initial.owner === undefined ? viewer : initial.owner,
    lastChangedAt: '2026-12-03T10:05:00Z',
    lastChangeSource: 'request',
    history: [historyEntry({ kind: 'created', changed_by: viewer })],
    materialHistory: {},
    ...initial,
  };

  const setups = new Map<string, State>([[SETUP_ID, state]]);
  /** The setup a request is about, if it exists. */
  const setupOf = (route: Route): State | undefined => {
    const found = setups.get(/\/setups\/([^/?]+)/.exec(route.request().url())?.[1] ?? '');
    return found?.exists ? found : undefined;
  };
  const noSetup = (route: Route) =>
    route.fulfill(problem(404, 'Not Found', 'The setup does not exist.'));

  /**
   * Route the calls about one setup. A change has to name the current version, and one that is
   * accepted makes the next version and states it (REQ-GR-051 to REQ-GR-053).
   */
  const onSetup = (pattern: string, handler: (route: Route) => Promise<void>) =>
    page.route(pattern, (route) => {
      const setup = setupOf(route);
      if (!setup || route.request().method() === 'GET' || !ownership(setup).may_change) {
        return handler(route);
      }
      const refused = versionProblem(
        route,
        {
          version: setup.version,
          by: setup.lastChangedBy,
          at: setup.lastChangedAt,
          source: setup.lastChangeSource,
          history: setup.history,
        },
        viewer,
      );
      if (refused) {
        return route.fulfill(refused);
      }
      const fulfill: Route['fulfill'] = (answer = {}) => {
        if ((answer.status ?? 200) >= 300) {
          return route.fulfill(answer);
        }
        setup.version += 1;
        Object.assign(setup, { lastChangedBy: viewer, lastChangeSource: 'request' });
        const json = answer.json as { setup_id?: string } | undefined;
        return route.fulfill({
          ...answer,
          ...(json?.setup_id ? { json: { ...json, ...lastChange(setup) } } : {}),
          headers: { ETag: `"${setup.version}"` },
        });
      };
      return handler(Object.create(route, { fulfill: { value: fulfill } }) as Route);
    });

  await page.route('**/api/v1/geometries/*/preview', (route) =>
    route.fulfill({ contentType: 'model/gltf-binary', body: PREVIEW }),
  );

  await page.route('**/api/v1/setups', (route) => {
    if (route.request().method() === 'POST') {
      const name = String(route.request().postDataJSON().name ?? '').trim();
      Object.assign(state, { exists: true, name, owner: viewer, mine: true });
      return route.fulfill({ status: 201, json: detail(state) });
    }
    // Newest first: a copy is listed above its original.
    const existing = [...setups.values()].filter((setup) => setup.exists).reverse();
    return route.fulfill({ json: existing.map(summary) });
  });

  await onSetup('**/api/v1/setups/*', (route) => {
    const method = route.request().method();
    const state = setupOf(route);
    if (!state) {
      return noSetup(route);
    }
    if (method !== 'GET' && !ownership(state).may_change) {
      return route.fulfill(
        problem(
          403,
          'Forbidden',
          'Only the owner of this setup can change it. Duplicate it to make your own copy.',
        ),
      );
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
          version: state.version + 1,
          lastChangeSource: 'processing',
        });
      }
    }
    return route.fulfill({ json: detail(state) });
  });

  let copies = 0;
  let contactsCreated = 0;
  await page.route('**/api/v1/setups/*/duplicate', (route) => {
    const source = setupOf(route);
    if (!source) {
      return noSetup(route);
    }
    if (source.pollsLeft !== null) {
      return route.fulfill(
        problem(
          409,
          'Conflict',
          'The geometry of this setup is still being processed. Wait until it has finished, then duplicate the setup.',
        ),
      );
    }
    copies += 1;
    const name = String(route.request().postDataJSON()?.name ?? `${source.name} copy`).trim();
    const newId = new Map(
      source.parts.map((part, i) => [
        part.part_id,
        `aaaaaaaa-0000-4000-8000-0000000${copies}000${i + 1}`,
      ]),
    );
    const copy: State = {
      ...source,
      setupId: `11111111-1111-4111-8111-00000000000${copies}`,
      name,
      // The copy belongs to whoever made it (REQ-OW-003).
      owner: viewer,
      mine: true,
      // A failed upload is not copied; mesh is never copied (REQ-ME-056).
      pendingFile: null,
      failure: null,
      mesh: null,
      uploads: [],
      version: 1,
      lastChangedBy: viewer,
      parts: structuredClone(source.parts).map((part) => ({
        ...part,
        part_id: newId.get(part.part_id)!,
      })),
      contacts: source.contacts.map((contact) => {
        contactsCreated += 1;
        const [a, b] = [newId.get(contact.part_a_id)!, newId.get(contact.part_b_id)!].sort();
        return {
          contact_id: `cccccccc-0000-4000-8000-00000000000${contactsCreated}`,
          part_a_id: a,
          part_b_id: b,
          friction_coefficient: contact.friction_coefficient,
        };
      }),
    };
    setups.set(copy.setupId, copy);
    return route.fulfill({ status: 201, json: detail(copy) });
  });

  await onSetup('**/api/v1/setups/*/geometry**', (route) => {
    const state = setupOf(route);
    if (!state) {
      return noSetup(route);
    }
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

  // Registered after the upload route, whose pattern also matches this path.
  await onSetup('**/api/v1/setups/*/geometry-import', (route) => {
    const state = setupOf(route);
    if (!state) {
      return noSetup(route);
    }
    if (state.pollsLeft !== null && state.failure === null) {
      return route.fulfill(
        problem(
          409,
          'Conflict',
          'The uploaded file of this setup is still being processed. Wait until it has finished.',
        ),
      );
    }
    Object.assign(state, { pollsLeft: null, pendingFile: null, failure: null });
    return route.fulfill({ status: 200, json: detail(state) });
  });

  await onSetup('**/api/v1/setups/*/parts/*', (route) => {
    const state = setupOf(route);
    if (!state) {
      return noSetup(route);
    }
    const partId = route.request().url().split('/').pop();
    const part = state.parts.find((p) => p.part_id === partId);
    const body = route.request().postDataJSON() as { name?: string; max_mesh_size_mm?: unknown };
    if (!part) {
      return route.fulfill(problem(404, 'Not Found', 'The part does not exist.'));
    }
    const name = body.name?.trim();
    if (
      name !== undefined &&
      state.parts.some((p) => p !== part && p.name.toLowerCase() === name.toLowerCase())
    ) {
      return route.fulfill(
        validationProblem('body.name', `Another part is already named "${name}".`),
      );
    }
    const size = body.max_mesh_size_mm;
    if (size !== undefined) {
      const largest = Math.max(...Object.values(part.dimensions_mm));
      if (typeof size !== 'number' || !(size >= 0.01)) {
        return route.fulfill(
          validationProblem(
            'body.max_mesh_size_mm',
            'Input should be greater than or equal to 0.01',
          ),
        );
      }
      if (size > largest) {
        return route.fulfill(
          validationProblem(
            'body.max_mesh_size_mm',
            `The maximum mesh size cannot be larger than the largest dimension of the part (${largest} mm).`,
          ),
        );
      }
      part.max_mesh_size_mm = size;
    }
    part.name = name ?? part.name;
    return route.fulfill({ json: partView(state, part) });
  });

  await onSetup('**/api/v1/setups/*/parts/*/material', (route) => {
    const state = setupOf(route);
    if (!state) {
      return noSetup(route);
    }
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

  await onSetup('**/api/v1/setups/*/parts/*/{fixation,movement,force}', (route) => {
    const state = setupOf(route);
    if (!state) {
      return noSetup(route);
    }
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

  await onSetup('**/api/v1/setups/*/contacts', (route) => {
    const state = setupOf(route);
    if (!state) {
      return noSetup(route);
    }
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

  await onSetup('**/api/v1/setups/*/contacts/*', (route) => {
    const state = setupOf(route);
    if (!state) {
      return noSetup(route);
    }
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
      last_changed_by: viewer,
      last_changed_at: CREATED,
      // The new material belongs to the signed-in user (REQ-OW-001).
      owner_display_name: viewer,
      may_change: true,
      // The stub does not work out the warnings of REQ-SI-108.
      warnings: [],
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
    if (method !== 'GET' && !material.may_change) {
      return route.fulfill(
        problem(
          403,
          'Forbidden',
          'Only the owner of this material can change it. Copy it to make your own version.',
        ),
      );
    }
    const refused =
      method === 'GET'
        ? null
        : versionProblem(
            route,
            {
              version: material.version,
              by: material.last_changed_by,
              at: material.last_changed_at,
              source: 'request',
              history: state.materialHistory[material.material_id],
            },
            viewer,
          );
    if (refused) {
      return route.fulfill(refused);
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
      Object.assign(material, body, {
        version: material.version + 1,
        last_changed_by: viewer,
      });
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
      last_changed_by: viewer,
      // The copy belongs to the signed-in user (REQ-OW-003).
      owner_display_name: viewer,
      may_change: true,
    };
    state.materials.push(copy);
    state.materialHistory[copy.material_id] = [
      historyEntry({
        kind: 'copied',
        changed_by: viewer,
        changes: [
          { field: 'material.source', subject: {}, old: null, new: source.name, unit: null },
        ],
      }),
    ];
    return route.fulfill({ status: 201, json: copy });
  });

  // Registered after "materials/*", so the fixed path is not read as an ID.
  await page.route('**/api/v1/materials/estimate-from-hardness', (route) => {
    const shoreA = Number(route.request().postDataJSON().shore_a);
    return shoreA >= 30 && shoreA <= 90
      ? route.fulfill({ json: estimate(shoreA) })
      : route.fulfill(validationProblem('body.shore_a', 'Enter a Shore A hardness from 30 to 90.'));
  });

  await page.route('**/api/v1/setups/*/history*', (route) => {
    const setup = setupOf(route);
    return setup ? historyPage(route, setup.history) : noSetup(route);
  });

  await page.route('**/api/v1/materials/*/history*', (route) => {
    const materialId = new URL(route.request().url()).pathname.split('/').at(-2) ?? '';
    return historyPage(route, state.materialHistory[materialId] ?? []);
  });

  // After setups/* so mesh paths are not treated as a setup id (Playwright LIFO).
  await page.route('**/api/v1/setups/*/mesh/preview', (route) => {
    const setup = setupOf(route);
    if (!setup?.mesh?.preview_available) {
      return route.fulfill(problem(404, 'Not Found', 'No mesh preview is available.'));
    }
    return route.fulfill({ contentType: 'model/gltf-binary', body: PREVIEW });
  });

  await page.route('**/api/v1/setups/*/mesh/failure', (route) => {
    const setup = setupOf(route);
    if (!setup) {
      return noSetup(route);
    }
    if (route.request().method() !== 'DELETE') {
      return route.fulfill(problem(405, 'Method Not Allowed', 'Unsupported.'));
    }
    if (setup.mesh?.state === 'generating') {
      return route.fulfill(problem(409, 'Conflict', 'A mesh is being generated for this setup.'));
    }
    if (setup.mesh) {
      setup.mesh = { ...setup.mesh, failure_detail: null };
    }
    return route.fulfill({ status: 204 });
  });

  await page.route('**/api/v1/setups/*/mesh', (route) => {
    const setup = setupOf(route);
    if (!setup) {
      return noSetup(route);
    }
    const method = route.request().method();
    if (method === 'GET') {
      return route.fulfill({ json: setup.mesh });
    }
    if (method === 'DELETE') {
      setup.mesh = null;
      return route.fulfill({ status: 204 });
    }
    if (method === 'POST') {
      if (!readiness(setup).ready) {
        return route.fulfill(problem(409, 'Conflict', 'The setup must be ready.'));
      }
      if (setup.meshRefusal) {
        return route.fulfill(problem(422, 'Unprocessable Entity', setup.meshRefusal));
      }
      setup.mesh = {
        state: 'ready',
        kind: 'sector',
        sector_angle_deg: 3,
        total_elements: 1200,
        total_nodes: 900,
        preview_available: true,
        may_change: ownership(setup).may_change,
        parts: setup.parts.map((part) => ({
          part_id: part.part_id,
          part_name: part.name,
          max_mesh_size_mm: part.max_mesh_size_mm,
          element_count: 400,
          node_count: 300,
          element_types: { hex8: 400 },
          quality_min: 0.5,
          quality_mean: 0.7,
          quality_below_threshold: 0,
        })),
      };
      return route.fulfill({ status: 202, json: setup.mesh });
    }
    return route.fulfill(problem(405, 'Method Not Allowed', 'Unsupported.'));
  });

  return { state, setups };
}
