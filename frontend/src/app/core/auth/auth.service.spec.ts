import { TestBed } from '@angular/core/testing';
import { HttpErrorResponse, provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { AuthService } from './auth.service';

const SESSION_URL = '/api/v1/auth/session';
const ACCOUNT = { sign_in_name: 'anna@example.com', display_name: 'Anna Example' };
const SESSION = {
  account: ACCOUNT,
  expires_at: '2026-12-09T10:00:00Z',
  idle_timeout_seconds: 28800,
};

describe('AuthService', () => {
  let auth: AuthService;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    auth = TestBed.inject(AuthService);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  function problem(status: number) {
    return { type: 'about:blank', title: 'Error', status };
  }

  it('REQ-AU-015: loadSession sets account on 200', async () => {
    const result = auth.loadSession();
    const req = http.expectOne(SESSION_URL);
    expect(req.request.method).toBe('GET');
    req.flush(SESSION);
    expect(await result).toEqual(ACCOUNT);
    expect(auth.account()).toEqual(ACCOUNT);
  });

  it('REQ-AU-030: loadSession sets account to null on 401', async () => {
    const result = auth.loadSession();
    http.expectOne(SESSION_URL).flush(problem(401), { status: 401, statusText: 'Unauthorized' });
    expect(await result).toBeNull();
    expect(auth.account()).toBeNull();
  });

  it('REQ-AU-030: loadSession rejects on other errors', async () => {
    const result = auth.loadSession();
    http.expectOne(SESSION_URL).flush(problem(503), { status: 503, statusText: 'Unavailable' });
    await expect(result).rejects.toBeInstanceOf(HttpErrorResponse);
  });

  it('REQ-AU-030: loadSession calls the API only once while a call is running', async () => {
    const first = auth.loadSession();
    const second = auth.loadSession();
    http.expectOne(SESSION_URL).flush(SESSION);
    expect(await first).toEqual(ACCOUNT);
    expect(await second).toEqual(ACCOUNT);
    auth.loadSession();
    http.expectOne(SESSION_URL).flush(SESSION);
  });

  it('REQ-AU-001: signIn posts sign_in_name and password and sets account', async () => {
    const result = auth.signIn('anna@example.com', 'a-long-password-1');
    const req = http.expectOne(SESSION_URL);
    expect(req.request.method).toBe('POST');
    expect(req.request.body).toEqual({
      sign_in_name: 'anna@example.com',
      password: 'a-long-password-1',
    });
    req.flush(SESSION);
    expect(await result).toEqual(ACCOUNT);
    expect(auth.account()).toEqual(ACCOUNT);
  });

  for (const status of [401, 403, 429, 503]) {
    it(`REQ-AU-036: signIn rejects with the HTTP status on ${status}`, async () => {
      const result = auth.signIn('anna@example.com', 'wrong');
      http.expectOne(SESSION_URL).flush(problem(status), { status, statusText: 'Error' });
      await expect(result).rejects.toMatchObject({ status });
      expect(auth.account()).toBeNull();
    });
  }

  it('REQ-AU-032: clear forgets the account', async () => {
    const result = auth.loadSession();
    http.expectOne(SESSION_URL).flush(SESSION);
    await result;
    auth.clear();
    expect(auth.account()).toBeNull();
  });
});
