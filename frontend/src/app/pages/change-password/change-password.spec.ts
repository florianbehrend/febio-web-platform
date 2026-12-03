import { TestBed } from '@angular/core/testing';
import { HttpErrorResponse, HttpHeaders } from '@angular/common/http';
import { ComponentFixture } from '@angular/core/testing';
import { AuthService } from '../../core/auth/auth.service';
import { ChangePassword } from './change-password';

describe('ChangePassword page', () => {
  const changePassword = vi.fn<(current: string, next: string) => Promise<void>>();
  let fixture: ComponentFixture<ChangePassword>;
  let el: HTMLElement;

  beforeEach(async () => {
    changePassword.mockReset();
    await TestBed.configureTestingModule({
      imports: [ChangePassword],
      providers: [{ provide: AuthService, useValue: { changePassword } }],
    }).compileComponents();
    fixture = TestBed.createComponent(ChangePassword);
    await fixture.whenStable();
    el = fixture.nativeElement as HTMLElement;
  });

  function inputs() {
    return Array.from(el.querySelectorAll<HTMLInputElement>('input'));
  }

  async function submit(current = 'old-password-1', next = 'new-password-12', repeat = next) {
    const [currentField, nextField, repeatField] = inputs();
    for (const [field, value] of [
      [currentField, current],
      [nextField, next],
      [repeatField, repeat],
    ] as const) {
      field.value = value;
      field.dispatchEvent(new Event('input'));
    }
    (el.querySelector('button[type="submit"]') as HTMLButtonElement).click();
    await fixture.whenStable();
    fixture.detectChanges();
  }

  function alertText() {
    return el.querySelector('[role="alert"]')?.textContent?.trim();
  }

  function errorTexts() {
    return Array.from(el.querySelectorAll('mat-error')).map((e) => e.textContent?.trim());
  }

  it('REQ-AU-037: shows the success text on 204 and resets the form', async () => {
    changePassword.mockResolvedValue(undefined);
    await submit();
    expect(changePassword).toHaveBeenCalledWith('old-password-1', 'new-password-12');
    expect(alertText()).toBe(
      'Your password has been changed. You stay signed in here; other devices have been signed out.',
    );
    expect(inputs().map((input) => input.value)).toEqual(['', '', '']);
    expect(errorTexts()).toEqual([]);
  });

  it('REQ-AU-037: shows "The current password is incorrect." on 403', async () => {
    changePassword.mockRejectedValue(new HttpErrorResponse({ status: 403 }));
    await submit();
    expect(alertText()).toBe('The current password is incorrect.');
  });

  it('REQ-AU-037: shows the server rule message under the new password field on 422', async () => {
    changePassword.mockRejectedValue(
      new HttpErrorResponse({
        status: 422,
        error: {
          title: 'Unprocessable Content',
          status: 422,
          errors: [
            { field: 'new_password', message: 'The password must have at least 12 characters.' },
          ],
        },
      }),
    );
    await submit('old-password-1', 'short', 'short');
    const newField = inputs()[1];
    const formField = newField.closest('mat-form-field') as HTMLElement;
    expect(formField.querySelector('mat-error')?.textContent?.trim()).toBe(
      'The password must have at least 12 characters.',
    );
  });

  it('REQ-AU-037: shows "The passwords do not match." without calling the API', async () => {
    await submit('old-password-1', 'new-password-12', 'new-password-13');
    expect(changePassword).not.toHaveBeenCalled();
    const repeatField = inputs()[2].closest('mat-form-field') as HTMLElement;
    expect(repeatField.querySelector('mat-error')?.textContent?.trim()).toBe(
      'The passwords do not match.',
    );
  });

  it('REQ-AU-036: shows "Too many failed attempts. Try again in N minutes." on 429, with N from Retry-After rounded up', async () => {
    changePassword.mockRejectedValue(
      new HttpErrorResponse({ status: 429, headers: new HttpHeaders({ 'Retry-After': '900' }) }),
    );
    await submit();
    expect(alertText()).toBe('Too many failed attempts. Try again in 15 minutes.');
  });

  it('REQ-AU-036: falls back to "Try again later." without Retry-After', async () => {
    changePassword.mockRejectedValue(new HttpErrorResponse({ status: 429 }));
    await submit();
    expect(alertText()).toBe('Too many failed attempts. Try again later.');
  });

  it('REQ-AU-037: shows "Try again later." for other errors', async () => {
    changePassword.mockRejectedValue(new HttpErrorResponse({ status: 503 }));
    await submit();
    expect(alertText()).toBe('The service is temporarily unavailable. Try again later.');
  });

  it('REQ-AU-037: fields use autocomplete current-password and new-password', () => {
    expect(inputs().map((input) => [input.type, input.getAttribute('autocomplete')])).toEqual([
      ['password', 'current-password'],
      ['password', 'new-password'],
      ['password', 'new-password'],
    ]);
    const labels = inputs().map(
      (input) => el.querySelector(`label[for="${input.id}"]`)?.textContent?.trim() ?? '',
    );
    expect(labels).toEqual(['Current password', 'New password', 'Repeat new password']);
  });
});
