import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { AuthService } from '../../core/auth/auth.service';
import { RELOAD_FAILED_MESSAGE, SetupStore } from './setup.store';
import {
  PARTS,
  SETUP_ID,
  STALE_PROBLEM,
  emptySetup,
  othersSetup,
  pendingImport,
  processingSetup,
  readySetup,
} from './testing/setup-fixtures';

const URL = `/api/v1/setups/${SETUP_ID}`;

describe('SetupStore', () => {
  let store: SetupStore;
  let http: HttpTestingController;

  beforeEach(() => {
    vi.useFakeTimers();
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting(), SetupStore],
    });
    store = TestBed.inject(SetupStore);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
    vi.useRealTimers();
  });

  it('loading a setup fills setup() and the load state', () => {
    expect(store.loadState()).toBe('loading');
    store.load(SETUP_ID);
    http.expectOne(URL).flush(readySetup());
    expect(store.loadState()).toBe('loaded');
    expect(store.setup()?.name).toBe('O-ring seal');
    expect(store.parts()).toEqual(PARTS);
  });

  it('reports an unknown setup as not found and other failures as an error', () => {
    store.load(SETUP_ID);
    http.expectOne(URL).flush({}, { status: 404, statusText: 'Not Found' });
    expect(store.loadState()).toBe('not-found');

    store.load(SETUP_ID);
    http.expectOne(URL).flush({}, { status: 503, statusText: 'Service Unavailable' });
    expect(store.loadState()).toBe('error');
  });

  it('REQ-ME-040: the view goes back to the geometry when the mesh preview is gone', () => {
    const withPreview = readySetup({
      mesh: { state: 'ready', preview_available: true, may_change: true, parts: [] },
    });
    store.load(SETUP_ID);
    http.expectOne(URL).flush(withPreview);
    store.setPreviewMode('mesh');
    expect(store.previewMode()).toBe('mesh');

    store.refresh(); // e.g. after the mesh was deleted
    http.expectOne(URL).flush(readySetup({ mesh: null }));
    expect(store.previewMode()).toBe('geometry');

    store.setPreviewMode('mesh'); // nothing to show
    expect(store.previewMode()).toBe('geometry');

    store.refresh();
    http.expectOne(URL).flush(withPreview);
    expect(store.previewMode()).toBe('geometry'); // a new mesh does not switch the view
  });

  it('REQ-ME-042: opening another setup shows its geometry with every part', () => {
    const withPreview = readySetup({
      mesh: { state: 'ready', preview_available: true, may_change: true, parts: [] },
    });
    store.load(SETUP_ID);
    http.expectOne(URL).flush(withPreview);
    store.setPreviewMode('mesh');
    store.togglePartVisibility(PARTS[0].body_id);

    // A copy has the same body IDs, so nothing may carry over to it.
    const COPY_ID = '44444444-4444-4444-8444-444444444444';
    store.load(COPY_ID);
    http.expectOne(`/api/v1/setups/${COPY_ID}`).flush({ ...withPreview, setup_id: COPY_ID });
    expect(store.previewMode()).toBe('geometry');
    expect(store.hiddenBodyIds()).toEqual([]);
  });

  it('REQ-SI-027: parts are enabled only while the setup has a geometry', () => {
    store.load(SETUP_ID);
    http.expectOne(URL).flush(emptySetup());
    expect(store.partsEnabled()).toBe(false);
    store.load(SETUP_ID);
    http.expectOne(URL).flush(readySetup());
    expect(store.partsEnabled()).toBe(true);
  });

  it('REQ-SI-014: polls once per second while the import is processing', () => {
    store.load(SETUP_ID);
    http.expectOne(URL).flush(processingSetup());
    expect(store.processing()).toBe(true);

    vi.advanceTimersByTime(999);
    http.expectNone(URL);
    vi.advanceTimersByTime(1);
    http.expectOne(URL).flush(processingSetup());
    vi.advanceTimersByTime(1000);
    http.expectOne(URL).flush(readySetup());

    expect(store.processing()).toBe(false);
    expect(store.parts().length).toBe(3);
    vi.advanceTimersByTime(5000);
    http.expectNone(URL); // polling stopped
  });

  it('REQ-SI-016: stops polling when the import has failed', () => {
    store.load(SETUP_ID);
    http.expectOne(URL).flush(processingSetup());
    vi.advanceTimersByTime(1000);
    http.expectOne(URL).flush(
      emptySetup({
        geometry_import: pendingImport('failed', 'The file contains no solid parts.'),
      }),
    );
    expect(store.importFailure()).toBe('The file contains no solid parts.');
    vi.advanceTimersByTime(5000);
    http.expectNone(URL);
  });

  it('keeps polling after a failed poll and stops when the store is destroyed', () => {
    store.load(SETUP_ID);
    http.expectOne(URL).flush(processingSetup());
    vi.advanceTimersByTime(1000);
    http.expectOne(URL).flush({}, { status: 503, statusText: 'Service Unavailable' });
    expect(store.loadState()).toBe('loaded'); // the screen stays as it is
    vi.advanceTimersByTime(1000);
    http.expectOne(URL).flush(processingSetup());

    TestBed.resetTestingModule();
    vi.advanceTimersByTime(5000);
    http.expectNone(URL);
  });

  it('REQ-SI-025: selection by part and by preview body, and clearing', () => {
    store.load(SETUP_ID);
    http.expectOne(URL).flush(readySetup());
    expect(store.selectedPartId()).toBeNull();

    store.select(PARTS[1].part_id);
    expect(store.selectedBodyId()).toBe(PARTS[1].body_id);
    store.selectBody(PARTS[2].body_id);
    expect(store.selectedPartId()).toBe(PARTS[2].part_id);
    store.selectBody('unknown-body');
    expect(store.selectedPartId()).toBeNull();
    store.select(PARTS[0].part_id);
    store.clearSelection();
    expect(store.selectedPartId()).toBeNull();
  });

  it('drops a selection whose part no longer exists after a reload', () => {
    store.load(SETUP_ID);
    http.expectOne(URL).flush(readySetup());
    store.select(PARTS[0].part_id);
    store.refresh();
    http.expectOne(URL).flush(emptySetup());
    expect(store.selectedPartId()).toBeNull();
  });

  it('REQ-SI-018: upload sends the file, shows the answer and starts polling', async () => {
    store.load(SETUP_ID);
    http.expectOne(URL).flush(readySetup());
    const file = new File(['ISO-10303-21;'], 'seal.step');

    const done = store.upload(file, true);
    expect(store.saving()).toBe(true);
    const request = http.expectOne(`${URL}/geometry?replace=true`);
    request.flush(readySetup({ geometry_import: pendingImport('processing') }));
    expect(await done).toBeNull();
    expect(store.saving()).toBe(false);
    expect(store.processing()).toBe(true);
    vi.advanceTimersByTime(1000);
    http.expectOne(URL).flush(readySetup());
  });

  it('REQ-SI-011: a refused upload returns the reason and changes nothing', async () => {
    store.load(SETUP_ID);
    http.expectOne(URL).flush(emptySetup());
    const done = store.upload(new File(['x'], 'model.x_t'), false);
    http
      .expectOne(`${URL}/geometry`)
      .flush(
        { status: 415, detail: 'Parasolid files are not supported.' },
        { status: 415, statusText: 'Unsupported Media Type' },
      );
    expect(await done).toEqual({
      fieldErrors: {},
      formError: 'Parasolid files are not supported.',
    });
    expect(store.setup()?.geometry_import).toBeNull();
  });

  it('REQ-SI-022, REQ-SI-023: renaming a part updates the list or returns the field error', async () => {
    store.load(SETUP_ID);
    http.expectOne(URL).flush(readySetup());
    const partUrl = `${URL}/parts/${PARTS[2].part_id}`;

    const renamed = store.renamePart(PARTS[2].part_id, 'O-Ring');
    http.expectOne(partUrl).flush({ ...PARTS[2], name: 'O-Ring' });
    expect(await renamed).toBeNull();
    expect(store.parts().map((p) => p.name)).toEqual(['Assembly', 'Assembly.2', 'O-Ring']);
    // REQ-SI-086: the readiness report names the parts, so the setup is read again.
    http
      .expectOne(URL)
      .flush(readySetup({ parts: [PARTS[0], PARTS[1], { ...PARTS[2], name: 'O-Ring' }] }));

    const refused = store.renamePart(PARTS[2].part_id, 'Assembly');
    http
      .expectOne(partUrl)
      .flush(
        { status: 422, errors: [{ field: 'body.name', message: 'Another part has this name.' }] },
        { status: 422, statusText: 'Unprocessable Content' },
      );
    expect((await refused)?.fieldErrors).toEqual({ name: 'Another part has this name.' });
    expect(store.parts()[2].name).toBe('O-Ring');
  });

  it('REQ-SI-071, REQ-SI-086: a mesh size is shown at once and the setup is read again', async () => {
    store.load(SETUP_ID);
    http.expectOne(URL).flush(readySetup());
    const partUrl = `${URL}/parts/${PARTS[2].part_id}`;

    const saved = store.setMeshSize(PARTS[2].part_id, 0.1);
    const request = http.expectOne(partUrl);
    expect([request.request.method, request.request.body]).toEqual([
      'PATCH',
      { max_mesh_size_mm: 0.1 },
    ]);
    request.flush({ ...PARTS[2], max_mesh_size_mm: 0.1 });
    expect(await saved).toBeNull();
    expect(store.parts()[2].max_mesh_size_mm).toBe(0.1);
    http.expectOne(URL).flush(readySetup());

    const refused = store.setMeshSize(PARTS[2].part_id, 500);
    http
      .expectOne(partUrl)
      .flush(
        { status: 422, errors: [{ field: 'body.max_mesh_size_mm', message: 'Too large.' }] },
        { status: 422, statusText: 'Unprocessable Content' },
      );
    expect((await refused)?.fieldErrors).toEqual({ max_mesh_size_mm: 'Too large.' });
    http.expectNone(URL);
  });

  it('REQ-SI-002: renaming the setup updates its name', async () => {
    store.load(SETUP_ID);
    http.expectOne(URL).flush(readySetup());
    const renamed = store.renameSetup('Seal v2');
    const request = http.expectOne(URL);
    expect(request.request.method).toBe('PATCH');
    request.flush(readySetup({ name: 'Seal v2' }));
    expect(await renamed).toBeNull();
    expect(store.setup()?.name).toBe('Seal v2');
  });

  it('REQ-OW-033: the setup is read-only unless the user may change it', () => {
    expect(store.readOnly()).toBe(true); // nothing loaded yet
    store.load(SETUP_ID);
    http.expectOne(URL).flush(readySetup());
    expect(store.readOnly()).toBe(false);
    store.load(SETUP_ID);
    http.expectOne(URL).flush(othersSetup());
    expect(store.readOnly()).toBe(true);
  });

  it('REQ-OW-034: a change refused as forbidden returns the reason and reads the setup again', async () => {
    store.load(SETUP_ID);
    http.expectOne(URL).flush(readySetup());
    const refused = store.renameSetup('Mine now');
    http.expectOne(URL).flush(
      {
        status: 403,
        title: 'Forbidden',
        detail: 'Only the owner of this setup can change it. Duplicate it to make your own copy.',
      },
      { status: 403, statusText: 'Forbidden' },
    );
    expect((await refused)?.formError).toContain('Only the owner of this setup');
    // Ownership moved meanwhile: the new answer makes the workspace read-only.
    http.expectOne(URL).flush(othersSetup());
    expect(store.readOnly()).toBe(true);
    expect(store.setup()?.name).toBe('O-ring seal');
  });

  it('REQ-OW-034: after a refusal as forbidden, the saves that wait are not sent', async () => {
    store.load(SETUP_ID);
    http.expectOne(URL).flush(readySetup());
    const running = store.setMeshSize(PARTS[0].part_id, 0.5);
    const waiting = store.setMeshSize(PARTS[1].part_id, 0.7);
    http.expectOne(`${URL}/parts/${PARTS[0].part_id}`).flush(
      {
        status: 403,
        title: 'Forbidden',
        detail: 'Only the owner of this setup can change it. Duplicate it to make your own copy.',
      },
      { status: 403, statusText: 'Forbidden' },
    );
    const [first, second] = await Promise.all([running, waiting]);
    expect(first?.forbidden).toBe(true);
    // The waiting size gets the same answer and is never sent.
    expect(second?.forbidden).toBe(true);
    expect(second?.formError).toContain('Only the owner of this setup');
    http.expectNone(`${URL}/parts/${PARTS[1].part_id}`);
    http.expectOne(URL).flush(othersSetup());
    expect(store.readOnly()).toBe(true);
  });

  describe('the version of the setup (spec 011, REQ-GR-083)', () => {
    const partUrl = (index: number) => `${URL}/parts/${PARTS[index].part_id}`;
    const made = (version: number) => ({ headers: { ETag: `"${version}"` } });
    const refusal = { status: 412, statusText: 'Precondition Failed' };
    /** The answer to a promise by now, or "open". */
    const now = <T>(promise: Promise<T>) => Promise.race([promise, Promise.resolve('open')]);

    beforeEach(() => {
      store.load(SETUP_ID);
      http.expectOne(URL).flush(readySetup({ version: 7 }));
    });

    it('REQ-GR-083: two saves of one setup go one after the other with the version of the previous answer', async () => {
      const first = store.renamePart(PARTS[0].part_id, 'Housing');
      const second = store.setForce(PARTS[1].part_id, { fx_n: 0, fy_n: -1, fz_n: 0 });
      const third = store.deleteContact('c1');

      const rename = http.expectOne(partUrl(0));
      expect(rename.request.headers.get('If-Match')).toBe('"7"');
      http.expectNone(`${partUrl(1)}/force`);
      rename.flush({ ...PARTS[0], name: 'Housing' }, made(8));
      expect(await first).toBeNull();

      // Sent before the setup was read again: the version comes from the answer.
      const read = http.expectOne(URL);
      const force = http.expectOne(`${partUrl(1)}/force`);
      expect(force.request.headers.get('If-Match')).toBe('"8"');
      force.flush(PARTS[1], made(9));
      expect(await second).toBeNull();

      const remove = http.expectOne(`${URL}/contacts/c1`);
      expect(remove.request.headers.get('If-Match')).toBe('"9"');
      remove.flush(null, { status: 204, statusText: 'No Content', ...made(10) });
      expect(await third).toBeNull();
      read.flush(readySetup({ version: 8 })); // late, see below
      http.match(URL).forEach((request) => request.flush(readySetup({ version: 10 })));
      expect(store.setup()?.version).toBe(10);
    });

    it('REQ-GR-083: a setup read before a save was answered does not bring back the old state', async () => {
      store.refresh();
      const read = http.expectOne(URL);
      const saved = store.renameSetup('Seal v2');
      http
        .expectOne((request) => request.method === 'PATCH')
        .flush(readySetup({ name: 'Seal v2', version: 8 }), made(8));
      await saved;
      read.flush(readySetup({ version: 7 }));
      expect(store.setup()?.name).toBe('Seal v2');

      void store.renameSetup('Seal v3');
      expect(http.expectOne(URL).request.headers.get('If-Match')).toBe('"8"');
    });

    it('REQ-GR-083: a refused save leaves the version for the next one', async () => {
      const refused = store.renamePart(PARTS[0].part_id, 'Assembly.2');
      const next = store.renamePart(PARTS[1].part_id, 'Seating');
      http
        .expectOne(partUrl(0))
        .flush({ detail: 'In use.' }, { status: 409, statusText: 'Conflict' });
      expect((await refused)?.formError).toBe('In use.');
      const request = http.expectOne(partUrl(1));
      expect(request.request.headers.get('If-Match')).toBe('"7"');
      request.flush(PARTS[1], made(8));
      expect(await next).toBeNull();
      http.expectOne(URL).flush(readySetup({ version: 8 }));
    });

    it('REQ-GR-083: a save that waits goes to its own setup when another one is opened', async () => {
      const COPY_ID = '44444444-4444-4444-8444-444444444444';
      const first = store.renamePart(PARTS[0].part_id, 'Housing');
      const second = store.renamePart(PARTS[1].part_id, 'Seating');
      store.load(COPY_ID);
      http
        .expectOne(`/api/v1/setups/${COPY_ID}`)
        .flush(readySetup({ setup_id: COPY_ID, name: 'Copy', version: 1 }));
      http.expectOne(partUrl(0)).flush(PARTS[0], made(8));
      await first;
      const waiting = http.expectOne(partUrl(1));
      expect(waiting.request.headers.get('If-Match')).toBe('"8"');
      waiting.flush(STALE_PROBLEM, refusal);
      expect((await second)?.stale).toBeDefined();
      // Neither the answer nor the refusal of the other setup touches the one that is open.
      expect(store.setup()?.name).toBe('Copy');
      expect(store.staleVersion()).toBeNull();
      void store.renameSetup('Copy 2');
      const rename = http.expectOne(`/api/v1/setups/${COPY_ID}`);
      expect(rename.request.headers.get('If-Match')).toBe('"1"');
    });

    it('REQ-GR-083: a 412 discards the queued saves', async () => {
      const first = store.renamePart(PARTS[0].part_id, 'Housing');
      const second = store.renamePart(PARTS[1].part_id, 'Seating');
      http.expectOne(partUrl(0)).flush(STALE_PROBLEM, refusal);
      expect((await first)?.stale?.last_changed_by).toBe('Bert Example');
      expect((await second)?.stale?.last_changed_by).toBe('Bert Example');
      http.expectNone(partUrl(1));
      expect(store.saving()).toBe(false);
    });

    it('REQ-GR-075: after a 412 nothing is read or sent until the user reloads', async () => {
      const refused = store.renameSetup('Mine');
      http.expectOne(URL).flush(STALE_PROBLEM, refusal);
      await refused;
      expect(store.staleVersion()?.current_version).toBe(8);
      const again = await now(store.renamePart(PARTS[0].part_id, 'Housing'));
      expect(again).toMatchObject({ stale: { current_version: 8 } });
      vi.advanceTimersByTime(5000);
      http.expectNone(() => true);

      const reloaded = store.reload();
      http.expectOne(URL).flush(readySetup({ name: 'By Bert', version: 8 }));
      expect(await reloaded).toBeNull();
      expect(store.staleVersion()).toBeNull();
      expect(store.reloads()).toBe(1);
      expect(store.setup()?.name).toBe('By Bert');

      void store.renameSetup('Mine');
      expect(http.expectOne(URL).request.headers.get('If-Match')).toBe('"8"');
    });

    it('REQ-GR-075: a 412 ends the polling, so what was typed is not replaced', async () => {
      store.refresh();
      http
        .expectOne(URL)
        .flush(readySetup({ version: 7, geometry_import: pendingImport('processing') }));
      vi.advanceTimersByTime(1000);
      const poll = http.expectOne(URL);
      const refused = store.renamePart(PARTS[0].part_id, 'Housing');
      http.expectOne(partUrl(0)).flush(STALE_PROBLEM, refusal);
      await refused;
      poll.flush(readySetup({ name: 'By Bert', version: 8 }));
      expect(store.setup()?.name).toBe('O-ring seal');
      vi.advanceTimersByTime(5000);
      http.expectNone(URL);
    });

    it('REQ-GR-075: a reload that fails keeps the banner and what was typed', async () => {
      const refused = store.renameSetup('Mine');
      http.expectOne(URL).flush(STALE_PROBLEM, refusal);
      await refused;
      const failed = store.reload();
      http.expectOne(URL).flush({}, { status: 503, statusText: 'Service Unavailable' });
      expect(await failed).toBe(RELOAD_FAILED_MESSAGE);
      expect(store.staleVersion()).not.toBeNull();
      expect(store.reloads()).toBe(0);
      expect(store.loadState()).toBe('loaded');

      const gone = store.reload();
      http.expectOne(URL).flush({}, { status: 404, statusText: 'Not Found' });
      expect(await gone).toBeNull();
      expect(store.loadState()).toBe('not-found');
    });

    describe('a save whose answer was lost', () => {
      const lost = { status: 503, statusText: 'Service Unavailable' };

      /** A rename of part 0 on version 7 without an answer of the API. */
      async function loseAnswer() {
        const saved = store.renamePart(PARTS[0].part_id, 'Housing');
        http.expectOne(partUrl(0)).flush({}, lost);
        expect((await saved)?.formError).toBe('Could not save. Try again.');
      }

      beforeEach(async () => {
        const loaded = TestBed.inject(AuthService).loadSession();
        http.expectOne('/api/v1/auth/session').flush({
          account: { sign_in_name: 'anna@example.com', display_name: 'Anna Example' },
        });
        await loaded;
      });

      it('REQ-GR-083: the retry reads the version first and is not refused for the own change', async () => {
        await loseAnswer();
        const retry = store.renamePart(PARTS[0].part_id, 'Housing');
        http.expectNone(partUrl(0));
        http.expectOne(URL).flush(readySetup({ version: 8, last_changed_by: 'Anna Example' }));
        await vi.advanceTimersByTimeAsync(0);
        const request = http.expectOne(partUrl(0));
        expect(request.request.headers.get('If-Match')).toBe('"8"');
        request.flush(PARTS[0], made(9));
        expect(await retry).toBeNull();
        http.expectOne(URL).flush(readySetup({ version: 9 }));
      });

      it('REQ-GR-083: a save that waited behind it goes on when the change was not made', async () => {
        const first = store.renamePart(PARTS[0].part_id, 'Housing');
        const second = store.renamePart(PARTS[1].part_id, 'Seating');
        http.expectOne(partUrl(0)).error(new ProgressEvent('error'));
        await first;
        http.expectNone(partUrl(1));
        http.expectOne(URL).flush(readySetup({ version: 7, last_changed_by: 'Bert Example' }));
        await vi.advanceTimersByTimeAsync(0);
        const request = http.expectOne(partUrl(1));
        expect(request.request.headers.get('If-Match')).toBe('"7"');
        request.flush(PARTS[1], made(8));
        expect(await second).toBeNull();
        http.expectOne(URL).flush(readySetup({ version: 8 }));
      });

      it.each([
        { version: 8, last_changed_by: 'Bert Example' },
        { version: 9, last_changed_by: 'Anna Example' }, // more than the one lost change
      ])('REQ-GR-053: the retry does not overwrite another change: %o', async (current) => {
        await loseAnswer();
        const retry = store.renamePart(PARTS[0].part_id, 'Housing');
        http.expectOne(URL).flush(readySetup(current));
        expect((await retry)?.stale?.last_changed_by).toBe(current.last_changed_by);
        http.expectNone(partUrl(0));
        expect(store.staleVersion()?.current_version).toBe(current.version);
        // REQ-CH-074: found by reading, so it states itself how much was changed since.
        expect(store.staleVersion()?.changes_since).toBe(current.version - 7);
        expect(store.heldVersion()).toBe(7);
      });

      it('REQ-GR-083: nothing is sent while the version cannot be read', async () => {
        await loseAnswer();
        const retry = store.renamePart(PARTS[0].part_id, 'Housing');
        http.expectOne(URL).flush({}, lost);
        expect((await retry)?.formError).toBe('Could not save. Try again.');
        http.expectNone(partUrl(0));
        void store.renamePart(PARTS[0].part_id, 'Housing');
        http.expectOne(URL); // reads again
      });

      it('REQ-GR-083: an upload that was taken back does not make the next change stale', async () => {
        const uploaded = store.upload(new File(['x'], 'seal.step'), true);
        http.expectOne((r) => r.url.startsWith(`${URL}/geometry`)).flush({}, lost);
        await uploaded;
        void store.renamePart(PARTS[0].part_id, 'Housing');
        http.expectOne(URL).flush(readySetup({ version: 9, last_changed_by: 'Anna Example' }));
        await vi.advanceTimersByTimeAsync(0);
        expect(http.expectOne(partUrl(0)).request.headers.get('If-Match')).toBe('"9"');
      });
    });

    it('REQ-GR-053: a save that waits keeps the version it was made on', async () => {
      store.refresh();
      http
        .expectOne(URL)
        .flush(readySetup({ version: 7, geometry_import: pendingImport('processing') }));
      const started = store.startMesh();
      const saved = store.renamePart(PARTS[0].part_id, 'Housing');
      vi.advanceTimersByTime(1000);
      http.expectOne(URL).flush(readySetup({ version: 8 })); // a change the user had not seen
      http.expectOne(`${URL}/mesh`).flush({ state: 'generating' });
      await started;
      http.match(URL).forEach((read) => read.flush(readySetup({ version: 8 })));
      const request = http.expectOne(partUrl(0));
      expect(request.request.headers.get('If-Match')).toBe('"7"');
      request.flush(STALE_PROBLEM, refusal);
      expect((await saved)?.stale).toBeDefined();
      // REQ-CH-074: "what changed" starts at the version the user saw, not at the one read since.
      expect(store.heldVersion()).toBe(7);
    });

    it('REQ-GR-075: a 412 from an earlier visit does not stop the setup from loading', async () => {
      const COPY_ID = '44444444-4444-4444-8444-444444444444';
      const saved = store.renamePart(PARTS[0].part_id, 'Housing');
      store.load(COPY_ID);
      http.expectOne(`/api/v1/setups/${COPY_ID}`);
      store.load(SETUP_ID);
      const read = http.expectOne(URL);
      http.expectOne(partUrl(0)).flush(STALE_PROBLEM, refusal);
      expect((await saved)?.stale).toBeDefined();
      read.flush(readySetup({ name: 'By Bert', version: 8 }));
      expect(store.loadState()).toBe('loaded');
      expect(store.setup()?.name).toBe('By Bert');
      expect(store.staleVersion()).toBeNull();
    });

    it('REQ-GR-054: a mesh operation names no version and keeps the known one', async () => {
      const started = store.startMesh();
      const start = http.expectOne(`${URL}/mesh`);
      expect(start.request.headers.has('If-Match')).toBe(false);
      start.flush({ state: 'generating' });
      await started;
      void store.renameSetup('Seal v2');
      const requests = http.match(URL);
      const patch = requests.find(({ request }) => request.method === 'PATCH');
      expect(patch?.request.headers.get('If-Match')).toBe('"7"');
    });
  });
});
