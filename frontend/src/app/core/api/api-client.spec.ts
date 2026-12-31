import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import type { Observable } from 'rxjs';
import { ApiClient, ifMatch, isAdminPath } from './api-client';
import type { ApiSchemas } from './api-client';

describe('ApiClient (ADR-009)', () => {
  let api: ApiClient;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    api = TestBed.inject(ApiClient);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  it('calls the health endpoint on the same origin and returns the typed body', () => {
    let status: string | undefined;
    api.getHealth().subscribe((report) => (status = report.status));

    const req = http.expectOne('/api/v1/health');
    expect(req.request.method).toBe('GET');
    req.flush({
      status: 'ok',
      checked_at: '2026-12-02T10:00:00Z',
      components: {
        backend: { status: 'ok' },
        database: { status: 'ok' },
        queue: { status: 'ok' },
        worker: { status: 'ok' },
      },
    });
    expect(status).toBe('ok');
  });

  describe('setups, geometry and parts (spec 003, REQ-SI-091)', () => {
    const ID = '3f0c1b0e-0000-4000-8000-000000000001';
    const PART = '3f0c1b0e-0000-4000-8000-000000000002';

    it('uses the documented paths and methods', () => {
      api.listSetups().subscribe();
      expect(http.expectOne('/api/v1/setups').request.method).toBe('GET');

      api.createSetup('Seal').subscribe();
      const create = http.expectOne('/api/v1/setups');
      expect([create.request.method, create.request.body]).toEqual(['POST', { name: 'Seal' }]);

      api.getSetup(ID).subscribe();
      expect(http.expectOne(`/api/v1/setups/${ID}`).request.method).toBe('GET');

      api.renameSetup(ID, 1, 'New').subscribe();
      const rename = http.expectOne(`/api/v1/setups/${ID}`);
      expect([rename.request.method, rename.request.body]).toEqual(['PATCH', { name: 'New' }]);

      api.deleteSetup(ID, 1).subscribe();
      expect(http.expectOne(`/api/v1/setups/${ID}`).request.method).toBe('DELETE');

      api.updatePart(ID, 1, PART, { name: 'O-Ring' }).subscribe();
      const part = http.expectOne(`/api/v1/setups/${ID}/parts/${PART}`);
      expect([part.request.method, part.request.body]).toEqual(['PATCH', { name: 'O-Ring' }]);
    });

    it('downloads the preview as binary data (REQ-SI-024)', () => {
      api.getGeometryPreview('geo-1').subscribe();
      const request = http.expectOne('/api/v1/geometries/geo-1/preview');
      expect([request.request.method, request.request.responseType]).toEqual([
        'GET',
        'arraybuffer',
      ]);
    });

    it('REQ-SI-105: dismisses a failed upload with DELETE on the import of the setup', () => {
      api.dismissGeometryImport(ID, 1).subscribe();
      const request = http.expectOne(`/api/v1/setups/${ID}/geometry-import`);
      expect(request.request.method).toBe('DELETE');
    });

    it('uploads the file as multipart and sends replace only when asked (REQ-SI-018)', () => {
      const file = new File(['ISO-10303-21;'], 'seal.step');

      api.uploadSetupGeometry(ID, 1, file, false).subscribe();
      const first = http.expectOne(`/api/v1/setups/${ID}/geometry`);
      expect(first.request.method).toBe('POST');
      expect((first.request.body as FormData).get('file')).toBe(file);
      expect(first.request.params.keys()).toEqual([]);

      api.uploadSetupGeometry(ID, 1, file, true).subscribe();
      const second = http.expectOne(`/api/v1/setups/${ID}/geometry?replace=true`);
      expect(second.request.params.get('replace')).toBe('true');
    });

    it('REQ-SI-091: encodes IDs, so an ID from the URL cannot reach another API path', () => {
      // The router decodes `/setups/..%2Fauth%2Fsession/geometry` to this setup ID.
      const evil = '../auth/session';
      const encoded = '..%2Fauth%2Fsession';
      const file = new File(['ISO-10303-21;'], 'seal.step');

      api.getSetup(evil).subscribe();
      api.renameSetup(evil, 1, 'New').subscribe();
      api.deleteSetup(evil, 1).subscribe();
      http.match(`/api/v1/setups/${encoded}`).forEach((req) => req.flush(null));

      api.uploadSetupGeometry(evil, 1, file, false).subscribe();
      http.expectOne(`/api/v1/setups/${encoded}/geometry`);

      api.updatePart(ID, 1, evil, { name: 'O-Ring' }).subscribe();
      http.expectOne(`/api/v1/setups/${ID}/parts/${encoded}`);

      api.getGeometryPreview(evil).subscribe();
      http.expectOne(`/api/v1/geometries/${encoded}/preview`);
      // afterEach: http.verify() fails if anything went to the decoded path.
    });
  });

  describe('the version of an item (spec 011)', () => {
    const ID = '3f0c1b0e-0000-4000-8000-000000000001';
    const OTHER = '3f0c1b0e-0000-4000-8000-000000000002';

    it('REQ-GR-052: ifMatch sends the quoted version', () => {
      expect(ifMatch(7)).toEqual({ headers: { 'If-Match': '"7"' } });
    });

    it('REQ-GR-052: every change of an existing setup or material names its version', () => {
      const force = { fx_n: 0, fy_n: -1, fz_n: 0 };
      const movement = { dx_mm: 0, dy_mm: -4, dz_mm: 0 };
      const contact = { part_a_id: ID, part_b_id: OTHER, friction_coefficient: 0.05 };
      const material = { name: 'NBR' } as ApiSchemas['MaterialInput'];
      const changes: Observable<unknown>[] = [
        api.renameSetup(ID, 7, 'New'),
        api.deleteSetup(ID, 7),
        api.uploadSetupGeometry(ID, 7, new File([], 'seal.step'), true),
        api.dismissGeometryImport(ID, 7),
        api.updatePart(ID, 7, OTHER, { name: 'O-Ring' }),
        api.assignPartMaterial(ID, 7, OTHER, ID),
        api.removePartMaterial(ID, 7, OTHER),
        api.setPartFixation(ID, 7, OTHER, { x: true, y: true, z: true }),
        api.removePartFixation(ID, 7, OTHER),
        api.setPartMovement(ID, 7, OTHER, movement),
        api.removePartMovement(ID, 7, OTHER),
        api.setPartForce(ID, 7, OTHER, force),
        api.removePartForce(ID, 7, OTHER),
        api.createContact(ID, 7, contact),
        api.updateContact(ID, 7, OTHER, 0.1),
        api.deleteContact(ID, 7, OTHER),
        api.updateMaterial(ID, 7, material),
        api.deleteMaterial(ID, 7),
      ];
      for (const change of changes) {
        change.subscribe();
        const { request } = http.expectOne(() => true);
        expect(request.headers.get('If-Match'), request.urlWithParams).toBe('"7"');
      }
    });

    it('REQ-GR-054: mesh operations and copies name no version', () => {
      const calls: Observable<unknown>[] = [
        api.startSetupMesh(ID),
        api.deleteSetupMesh(ID),
        api.dismissSetupMeshFailure(ID),
        api.duplicateSetup(ID),
        api.copyMaterial(ID),
      ];
      for (const call of calls) {
        call.subscribe();
        expect(http.expectOne(() => true).request.headers.has('If-Match')).toBe(false);
      }
    });

    it('REQ-GR-050: returns the version a change made, from the ETag', () => {
      const versions: (number | null)[] = [];
      for (const etag of ['"8"', 'W/"9"', null]) {
        api.deleteContact(ID, 7, OTHER).subscribe(({ version }) => versions.push(version));
        http
          .expectOne(() => true)
          .flush(null, { status: 204, statusText: '', headers: etag ? { ETag: etag } : {} });
      }
      expect(versions).toEqual([8, 9, null]);
    });
  });

  describe('administration (spec 013)', () => {
    const ID = '3f0c1b0e-0000-4000-8000-0000000000aa';

    it('REQ-AD-010, REQ-AD-062: uses the documented paths and methods', () => {
      api.adminListAccounts().subscribe();
      expect(http.expectOne('/api/v1/admin/accounts').request.method).toBe('GET');

      const account = {
        sign_in_name: 'dan@example.com',
        display_name: 'Dan Example',
        temporary_password: 'a-temporary-password',
      };
      api.adminCreateAccount(account).subscribe();
      const create = http.expectOne('/api/v1/admin/accounts');
      expect([create.request.method, create.request.body]).toEqual(['POST', account]);

      api.adminSetTemporaryPassword(ID, { temporary_password: 'a-temporary-password' }).subscribe();
      const password = http.expectOne(`/api/v1/admin/accounts/${ID}/temporary-password`);
      expect([password.request.method, password.request.body]).toEqual([
        'PUT',
        { temporary_password: 'a-temporary-password' },
      ]);

      api.adminDeactivateAccount(ID).subscribe();
      expect(http.expectOne(`/api/v1/admin/accounts/${ID}/deactivate`).request.method).toBe('POST');

      api.adminReactivateAccount(ID).subscribe();
      expect(http.expectOne(`/api/v1/admin/accounts/${ID}/reactivate`).request.method).toBe('POST');

      api.adminGrantAdministrator(ID).subscribe();
      expect(http.expectOne(`/api/v1/admin/accounts/${ID}/administrator`).request.method).toBe(
        'PUT',
      );

      api.adminRevokeAdministrator(ID).subscribe();
      expect(http.expectOne(`/api/v1/admin/accounts/${ID}/administrator`).request.method).toBe(
        'DELETE',
      );

      api.adminListRecord().subscribe();
      expect(http.expectOne('/api/v1/admin/record').request.method).toBe('GET');

      api.adminListRecord('b2xkZXI').subscribe();
      expect(http.expectOne('/api/v1/admin/record?cursor=b2xkZXI').request.method).toBe('GET');
    });

    it('REQ-AD-030, REQ-AD-031, REQ-AD-033: ownership uses the documented paths and methods', () => {
      api.adminOwnershipOverview().subscribe();
      expect(http.expectOne('/api/v1/admin/ownership').request.method).toBe('GET');

      const selection = {
        source: { kind: 'account' as const, account_id: ID },
        only: 'setups' as const,
        to_account_id: '3f0c1b0e-0000-4000-8000-0000000000bb',
      };
      api.adminPreviewTransfer(selection).subscribe();
      const preview = http.expectOne('/api/v1/admin/ownership/transfers/preview');
      expect([preview.request.method, preview.request.body]).toEqual(['POST', selection]);

      api.adminTransferOwnership(selection).subscribe();
      const transfer = http.expectOne('/api/v1/admin/ownership/transfers');
      expect([transfer.request.method, transfer.request.body]).toEqual(['POST', selection]);
    });

    it('REQ-SI-091: encodes the account ID', () => {
      api.adminDeactivateAccount('../record').subscribe();
      http.expectOne('/api/v1/admin/accounts/..%2Frecord/deactivate');
    });

    it('REQ-AD-088: tells the Administration operations from the others', () => {
      expect(isAdminPath('/api/v1/admin/accounts')).toBe(true);
      expect(isAdminPath('/api/v1/admin/record?cursor=a')).toBe(true);
      expect(isAdminPath('/api/v1/administrators')).toBe(false);
      expect(isAdminPath('/api/v1/materials')).toBe(false);
    });
  });
});
