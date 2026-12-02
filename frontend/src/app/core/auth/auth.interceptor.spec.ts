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
  let http: HttpClient;
  let backend: HttpTestingController;
  let navigate: ReturnType<typeof vi.spyOn>;

  beforeEach(async () => {
    clear.mockReset();
    TestBed.configureTestingModule({
      providers: [
        provideRouter([{ path: '**', component: Blank }]),
        provideHttpClient(withInterceptors([authInterceptor])),
        provideHttpClientTesting(),
        { provide: AuthService, useValue: { clear } },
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
});
