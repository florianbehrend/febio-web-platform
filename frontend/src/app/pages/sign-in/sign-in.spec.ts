import { TestBed } from '@angular/core/testing';
import { Component } from '@angular/core';
import { HttpErrorResponse, HttpHeaders } from '@angular/common/http';
import { Router, provideRouter } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { AuthService } from '../../core/auth/auth.service';
import type { AccountView } from '../../core/auth/auth.service';
import { SignIn } from './sign-in';

@Component({ template: '' })
class Blank {}

const ACCOUNT: AccountView = { sign_in_name: 'anna@example.com', display_name: 'Anna Example' };

describe('SignIn page', () => {
  const signIn = vi.fn<(name: string, password: string) => Promise<AccountView>>();
  let harness: RouterTestingHarness;

  beforeEach(async () => {
    signIn.mockReset();
    TestBed.configureTestingModule({
      providers: [
        provideRouter([
          { path: 'sign-in', component: SignIn },
          { path: '**', component: Blank },
        ]),
        { provide: AuthService, useValue: { signIn } },
      ],
    });
    harness = await RouterTestingHarness.create();
  });

  afterEach(() => {
    TestBed.resetTestingModule();
  });

  async function open(url = '/sign-in?returnUrl=%2Fprojects%2F42%3Ftab%3Da') {
    await harness.navigateByUrl(url, SignIn);
    return harness.routeNativeElement as HTMLElement;
  }

  function input(el: HTMLElement, autocomplete: string) {
    return el.querySelector(`input[autocomplete="${autocomplete}"]`) as HTMLInputElement;
  }

  async function submit(el: HTMLElement, name = 'anna@example.com', password = 'a-password') {
    for (const [field, value] of [
      [input(el, 'username'), name],
      [input(el, 'current-password'), password],
    ] as const) {
      field.value = value;
      field.dispatchEvent(new Event('input'));
    }
    (el.querySelector('button[type="submit"]') as HTMLButtonElement).click();
    await harness.fixture.whenStable();
    harness.detectChanges();
  }

  function alertText(el: HTMLElement) {
    return el.querySelector('[role="alert"]')?.textContent?.trim();
  }

  it('REQ-AU-036: shows "The sign-in name or password is incorrect." on 401', async () => {
    signIn.mockRejectedValue(new HttpErrorResponse({ status: 401 }));
    const el = await open();
    await submit(el);
    expect(alertText(el)).toBe('The sign-in name or password is incorrect.');
  });

  for (const status of [503, 0]) {
    it(`REQ-AU-036: shows "The service is temporarily unavailable. Try again later." on ${status === 0 ? 'network error' : status}`, async () => {
      signIn.mockRejectedValue(new HttpErrorResponse({ status }));
      const el = await open();
      await submit(el);
      expect(alertText(el)).toBe('The service is temporarily unavailable. Try again later.');
    });
  }

  it('REQ-AU-036: shows "The request was blocked. Reload the page and try again." on 403', async () => {
    signIn.mockRejectedValue(new HttpErrorResponse({ status: 403 }));
    const el = await open();
    await submit(el);
    expect(alertText(el)).toBe('The request was blocked. Reload the page and try again.');
  });

  it('REQ-AU-036: shows "Too many failed attempts. Try again in N minutes." on 429, with N from Retry-After rounded up', async () => {
    signIn.mockRejectedValue(
      new HttpErrorResponse({ status: 429, headers: new HttpHeaders({ 'Retry-After': '61' }) }),
    );
    const el = await open();
    await submit(el);
    expect(alertText(el)).toBe('Too many failed attempts. Try again in 2 minutes.');
  });

  it('REQ-AU-036: falls back to "Try again later." without Retry-After', async () => {
    signIn.mockRejectedValue(new HttpErrorResponse({ status: 429 }));
    const el = await open();
    await submit(el);
    expect(alertText(el)).toBe('Too many failed attempts. Try again later.');
  });

  it('REQ-AU-036: the message is in an element with role="alert"', async () => {
    signIn.mockRejectedValue(new HttpErrorResponse({ status: 401 }));
    const el = await open();
    expect(alertText(el) ?? '').toBe('');
    await submit(el);
    expect(el.querySelectorAll('[role="alert"]')).toHaveLength(1);
  });

  it('REQ-AU-036: clears the password but keeps the name after a failure', async () => {
    signIn.mockRejectedValue(new HttpErrorResponse({ status: 401 }));
    const el = await open();
    await submit(el, 'anna@example.com', 'wrong-password');
    expect(input(el, 'username').value).toBe('anna@example.com');
    expect(input(el, 'current-password').value).toBe('');
  });

  it('REQ-AU-036: the cleared password field shows no "required" error after a failure', async () => {
    signIn.mockRejectedValue(new HttpErrorResponse({ status: 401 }));
    const el = await open();
    await submit(el, 'anna@example.com', 'wrong-password');
    expect(alertText(el)).toBe('The sign-in name or password is incorrect.');
    expect(el.querySelectorAll('mat-error')).toHaveLength(0);
  });

  it('REQ-AU-031: navigates to the validated returnUrl after success', async () => {
    signIn.mockResolvedValue(ACCOUNT);
    const el = await open();
    await submit(el);
    expect(signIn).toHaveBeenCalledWith('anna@example.com', 'a-password');
    expect(TestBed.inject(Router).url).toBe('/projects/42?tab=a');
  });

  it('REQ-AU-031: an unsafe returnUrl leads to the start page', async () => {
    signIn.mockResolvedValue(ACCOUNT);
    const el = await open('/sign-in?returnUrl=%2F%2Fevil.example');
    await submit(el);
    expect(TestBed.inject(Router).url).toBe('/');
  });

  it('REQ-AU-036: does not send an incomplete form', async () => {
    const el = await open();
    await submit(el, '', '');
    expect(signIn).not.toHaveBeenCalled();
  });

  it('REQ-AU-036: fields have autocomplete username and current-password and a labelled show/hide toggle', async () => {
    const el = await open();
    const name = input(el, 'username');
    const password = input(el, 'current-password');
    expect(name.getAttribute('maxlength')).toBe('254');
    expect(password.type).toBe('password');
    expect(el.querySelector(`label[for="${name.id}"]`)?.textContent).toContain('Sign-in name');
    expect(el.querySelector(`label[for="${password.id}"]`)?.textContent).toContain('Password');

    const toggle = el.querySelector('button[aria-label="Show password"]') as HTMLButtonElement;
    expect(toggle).not.toBeNull();
    toggle.click();
    harness.detectChanges();
    expect(password.type).toBe('text');
    expect(toggle.getAttribute('aria-label')).toBe('Hide password');
  });

  it('REQ-AU-036: the button is disabled and a progress bar shows while signing in', async () => {
    signIn.mockReturnValue(new Promise(() => undefined));
    const el = await open();
    expect(el.querySelector('mat-progress-bar')).toBeNull();
    await submit(el);
    const button = el.querySelector('button[type="submit"]') as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    expect(el.querySelector('mat-progress-bar')).not.toBeNull();
  });
});
