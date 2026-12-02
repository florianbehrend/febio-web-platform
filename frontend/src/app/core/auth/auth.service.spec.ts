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

  async function signedIn() {
    const result = auth.loadSession();
    http.expectOne(SESSION_URL).flush(SESSION);
    await result;
  }

  it('REQ-AU-034: signOut calls DELETE and clears the account', async () => {
    await signedIn();
    const result = auth.signOut();
    const req = http.expectOne(SESSION_URL);
    expect(req.request.method).toBe('DELETE');
    req.flush(null, { status: 204, statusText: 'No Content' });
    await result;
    expect(auth.account()).toBeNull();
  });

  it('REQ-AU-034: signOut calls DELETE and clears the account even when the call fails', async () => {
    await signedIn();
    const result = auth.signOut();
    http.expectOne(SESSION_URL).flush(problem(503), { status: 503, statusText: 'Unavailable' });
    await expect(result).resolves.toBeUndefined();
    expect(auth.account()).toBeNull();
  });

  it('REQ-AU-028: changePassword posts current_password and new_password', async () => {
    const result = auth.changePassword('old-password-1', 'new-password-12');
    const req = http.expectOne('/api/v1/auth/password');
    expect(req.request.method).toBe('POST');
    expect(req.request.body).toEqual({
      current_password: 'old-password-1',
      new_password: 'new-password-12',
    });
    req.flush(null, { status: 204, statusText: 'No Content' });
    await expect(result).resolves.toBeUndefined();
  });

  it('REQ-AU-037: changePassword rejects with the HTTP status', async () => {
    const result = auth.changePassword('wrong', 'new-password-12');
    http.expectOne('/api/v1/auth/password').flush(problem(403), {
      status: 403,
      statusText: 'Forbidden',
    });
    await expect(result).rejects.toMatchObject({ status: 403 });
  });

  it('REQ-AU-032: clear forgets the account', async () => {
    const result = auth.loadSession();
    http.expectOne(SESSION_URL).flush(SESSION);
    await result;
    auth.clear();
    expect(auth.account()).toBeNull();
  });
});
