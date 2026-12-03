import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ApiClient } from './api-client';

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
});
