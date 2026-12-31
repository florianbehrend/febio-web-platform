import { TestBed } from '@angular/core/testing';
import { Component } from '@angular/core';
import { HttpClient, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { Router, provideRouter } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { authInterceptor } from './auth.interceptor';
import { AuthService } from './auth.service';

@Component({ template: '' })
class Blank {}

describe('authInterceptor', () => {
  const clear = vi.fn();
  const passwordChangeRequired = vi.fn();
  const administratorRoleTakenBack = vi.fn();
  let http: HttpClient;
  let backend: HttpTestingController;
  let navigate: ReturnType<typeof vi.spyOn>;

  beforeEach(async () => {
    clear.mockReset();
    passwordChangeRequired.mockReset();
    administratorRoleTakenBack.mockReset();
    TestBed.configureTestingModule({
      providers: [
        provideRouter([{ path: '**', component: Blank }]),
        provideHttpClient(withInterceptors([authInterceptor])),
        provideHttpClientTesting(),
        {
          provide: AuthService,
          useValue: { clear, passwordChangeRequired, administratorRoleTakenBack },
        },
      ],
    });
    http = TestBed.inject(HttpClient);
    backend = TestBed.inject(HttpTestingController);
    const router = TestBed.inject(Router);
    await router.navigateByUrl('/projects/42?tab=a');
    navigate = vi.spyOn(router, 'navigate').mockResolvedValue(true);
  });

  afterEach(() => backend.verify());

  const unauthorized = { status: 401, statusText: 'Unauthorized' };

  it('REQ-AU-032: 401 from a protected request clears the account and navigates to /sign-in with the current URL as returnUrl', async () => {
    const result = firstValueFrom(http.get('/api/v1/jobs/1'));
    backend.expectOne('/api/v1/jobs/1').flush({ status: 401 }, unauthorized);
    await expect(result).rejects.toMatchObject({ status: 401 });
    expect(clear).toHaveBeenCalledOnce();
    expect(navigate).toHaveBeenCalledWith(['/sign-in'], {
      queryParams: { returnUrl: '/projects/42?tab=a' },
    });
  });

  it('REQ-AU-032: 401 on the sign-in screen keeps its returnUrl instead of nesting it', async () => {
    await TestBed.inject(Router).navigateByUrl('/sign-in?returnUrl=%2Fprojects');
    const result = firstValueFrom(http.get('/api/v1/auth/session'));
    backend.expectOne('/api/v1/auth/session').flush({ status: 401 }, unauthorized);
    await expect(result).rejects.toMatchObject({ status: 401 });
    expect(clear).toHaveBeenCalledOnce();
    expect(navigate).not.toHaveBeenCalled();
  });

  it('REQ-AU-032: 401 from POST /api/v1/auth/session does not navigate', async () => {
    const result = firstValueFrom(http.post('/api/v1/auth/session', {}));
    backend.expectOne('/api/v1/auth/session').flush({ status: 401 }, unauthorized);
    await expect(result).rejects.toMatchObject({ status: 401 });
    expect(clear).not.toHaveBeenCalled();
    expect(navigate).not.toHaveBeenCalled();
  });

  it('REQ-AU-032: other statuses pass through unchanged', async () => {
    const result = firstValueFrom(http.get('/api/v1/jobs/1'));
    backend.expectOne('/api/v1/jobs/1').flush({ status: 404 }, { status: 404, statusText: 'NF' });
    await expect(result).rejects.toMatchObject({ status: 404 });
    const ok = firstValueFrom(http.get('/api/v1/health'));
    backend.expectOne('/api/v1/health').flush({ status: 'ok' });
    expect(await ok).toEqual({ status: 'ok' });
    expect(clear).not.toHaveBeenCalled();
    expect(navigate).not.toHaveBeenCalled();
  });

  it('REQ-AU-032: the request is not retried', async () => {
    const result = firstValueFrom(http.get('/api/v1/jobs/1'));
    backend.expectOne('/api/v1/jobs/1').flush({ status: 401 }, unauthorized);
    await expect(result).rejects.toBeTruthy();
    backend.expectNone('/api/v1/jobs/1');
  });

  const forbidden = { status: 403, statusText: 'Forbidden' };
  const mustChange = {
    type: 'about:blank',
    title: 'Password change required',
    status: 403,
    code: 'password_change_required',
  };
  const notAllowed = {
    type: 'about:blank',
    title: 'Not allowed',
    status: 403,
    code: 'not_administrator',
  };

  it('REQ-AD-085: 403 "password_change_required" leads to the change-password page, remembering the current page', async () => {
    const result = firstValueFrom(http.get('/api/v1/materials'));
    backend.expectOne('/api/v1/materials').flush(mustChange, forbidden);
    await expect(result).rejects.toMatchObject({ status: 403 });
    expect(passwordChangeRequired).toHaveBeenCalledOnce();
    expect(navigate).toHaveBeenCalledWith(['/account/password'], {
      queryParams: { returnUrl: '/projects/42?tab=a' },
    });
    expect(clear).not.toHaveBeenCalled();
    expect(administratorRoleTakenBack).not.toHaveBeenCalled();
  });

  it('REQ-AD-085: 403 "password_change_required" on the change-password page keeps its returnUrl', async () => {
    await TestBed.inject(Router).navigateByUrl('/account/password?returnUrl=%2Fmaterials');
    const result = firstValueFrom(http.get('/api/v1/admin/accounts'));
    backend.expectOne('/api/v1/admin/accounts').flush(mustChange, forbidden);
    await expect(result).rejects.toMatchObject({ status: 403 });
    expect(passwordChangeRequired).toHaveBeenCalledOnce();
    expect(navigate).not.toHaveBeenCalled();
    expect(administratorRoleTakenBack).not.toHaveBeenCalled();
  });

  it('REQ-AD-088: 403 "not allowed" from an Administration request notes the taken-back role and shows the start page', async () => {
    for (const [method, url] of [
      ['GET', '/api/v1/admin/accounts'],
      ['POST', '/api/v1/admin/accounts/7/deactivate'],
      ['GET', '/api/v1/admin/record?limit=50'],
    ]) {
      administratorRoleTakenBack.mockReset();
      navigate.mockClear();
      const result = firstValueFrom(http.request(method, url));
      backend.expectOne(url).flush(notAllowed, forbidden);
      await expect(result).rejects.toMatchObject({ status: 403 });
      expect(administratorRoleTakenBack).toHaveBeenCalledOnce();
      expect(navigate).toHaveBeenCalledWith(['/']);
    }
    expect(passwordChangeRequired).not.toHaveBeenCalled();
  });

  it('REQ-AD-088: another 403 from an Administration request does not mean the role was taken back', async () => {
    // A refused cross-site request (REQ-AU-014) has no code; the role is unchanged.
    const crossSite = { type: 'about:blank', title: 'Forbidden', status: 403 };
    const result = firstValueFrom(http.post('/api/v1/admin/accounts/7/deactivate', {}));
    backend.expectOne('/api/v1/admin/accounts/7/deactivate').flush(crossSite, forbidden);
    await expect(result).rejects.toMatchObject({ status: 403 });
    expect(administratorRoleTakenBack).not.toHaveBeenCalled();
    expect(passwordChangeRequired).not.toHaveBeenCalled();
    expect(navigate).not.toHaveBeenCalled();
  });

  it('REQ-AD-088: 403 from other requests stays with the page that asked (REQ-OW-034)', async () => {
    for (const url of ['/api/v1/materials/1', '/api/v1/administrators', '/api/v1/auth/password']) {
      const result = firstValueFrom(http.post(url, {}));
      backend.expectOne(url).flush(notAllowed, forbidden);
      await expect(result).rejects.toMatchObject({ status: 403 });
    }
    expect(administratorRoleTakenBack).not.toHaveBeenCalled();
    expect(passwordChangeRequired).not.toHaveBeenCalled();
    expect(navigate).not.toHaveBeenCalled();
  });
});
