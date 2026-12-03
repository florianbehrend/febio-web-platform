import { TestBed } from '@angular/core/testing';
import { Router, provideRouter } from '@angular/router';
import { safeReturnUrl } from './return-url';

describe('safeReturnUrl', () => {
  let router: Router;

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideRouter([])] });
    router = TestBed.inject(Router);
  });

  it('REQ-AU-031: accepts /projects/42?tab=a', () => {
    expect(safeReturnUrl('/projects/42?tab=a', router)).toBe('/projects/42?tab=a');
  });

  it('REQ-AU-031: rejects //evil.example', () => {
    expect(safeReturnUrl('//evil.example', router)).toBe('/');
  });

  it('REQ-AU-031: rejects /\\evil.example', () => {
    expect(safeReturnUrl('/\\evil.example', router)).toBe('/');
  });

  it('REQ-AU-031: rejects https://evil.example and javascript:alert(1)', () => {
    expect(safeReturnUrl('https://evil.example', router)).toBe('/');
    expect(safeReturnUrl('javascript:alert(1)', router)).toBe('/');
  });

  it('REQ-AU-031: rejects empty or missing and falls back to /', () => {
    expect(safeReturnUrl('', router)).toBe('/');
    expect(safeReturnUrl(null, router)).toBe('/');
    expect(safeReturnUrl(undefined, router)).toBe('/');
  });

  it('REQ-AU-031: rejects /sign-in itself and falls back to /', () => {
    expect(safeReturnUrl('/sign-in', router)).toBe('/');
    expect(safeReturnUrl('/sign-in?returnUrl=%2Fprojects', router)).toBe('/');
  });

  it('REQ-AU-031: rejects URLs with control characters', () => {
    expect(safeReturnUrl('/\t/evil.example', router)).toBe('/');
  });
});
