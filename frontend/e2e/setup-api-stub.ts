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

interface Part {
  part_id: string;
  body_id: string;
  name: string;
  source_name: string;
  dimensions_mm: { x: number; y: number; z: number };
  volume_mm3: number;
  max_mesh_size_mm: number;
  held_stiff: boolean;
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
    parts: state.hasGeometry ? state.parts : [],
    contacts: [],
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
    return route.fulfill({ json: part });
  });

  return { state };
}
