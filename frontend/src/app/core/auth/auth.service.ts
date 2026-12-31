import { HttpErrorResponse } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { ApiClient, ApiSchemas } from '../api/api-client';

export type AccountView = ApiSchemas['AccountView'];

/**
 * The session answer. Both facts of REQ-AD-008 count as "no" when an answer lacks them, so
 * the app never offers Administration on a guess.
 */
type Session = Pick<ApiSchemas['SessionView'], 'account'> &
  Partial<Pick<ApiSchemas['SessionView'], 'is_administrator' | 'must_change_password'>>;

/** Shown on the start page after the role was taken back (contracts/ui-screens.md). */
export const ROLE_TAKEN_BACK_MESSAGE = 'Your administrator role was taken back.';

/**
 * Who is signed in (research R10), whether they are an administrator and whether they must
 * change their password (spec 013, REQ-AD-008). The session itself is an HttpOnly cookie
 * handled by the browser; nothing is kept in localStorage or sessionStorage (REQ-AU-025).
 * The backend decides what an account may do; these facts only choose what the app shows.
 */
@Injectable({ providedIn: 'root' })
export class AuthService {
  private readonly api = inject(ApiClient);
  private readonly current = signal<AccountView | null>(null);
  private readonly administrator = signal(false);
  private readonly mustChange = signal(false);
  private readonly roleNote = signal(false);
  private pending: Promise<AccountView | null> | null = null;

  /** The signed-in account, or `null` while signed out or not known yet. */
  readonly account = this.current.asReadonly();
  /** The signed-in account has the administrator role (REQ-AD-080). */
  readonly isAdministrator = this.administrator.asReadonly();
  /** The password was set by an administrator and must be changed first (REQ-AD-085). */
  readonly mustChangePassword = this.mustChange.asReadonly();
  /** The role was taken back while the user worked in Administration (REQ-AD-088). */
  readonly roleTakenBack = this.roleNote.asReadonly();

  /**
   * Ask the backend whether a session exists (REQ-AU-015) and read the role and the password
   * mark again (REQ-AD-008). Resolves to the account or `null` on 401; rejects on any other
   * error. Concurrent callers share one request.
   */
  loadSession(): Promise<AccountView | null> {
    this.pending ??= firstValueFrom(this.api.getSession())
      .then(
        (session) => this.read(session),
        (error: unknown) => {
          if (error instanceof HttpErrorResponse && error.status === 401) {
            this.clear();
            return null;
          }
          throw error;
        },
      )
      .finally(() => (this.pending = null));
    return this.pending;
  }

  /** Sign in (REQ-AU-001). Rejects with the `HttpErrorResponse`, whose `status` tells why. */
  async signIn(signInName: string, password: string): Promise<AccountView> {
    const session = await firstValueFrom(this.api.signIn({ sign_in_name: signInName, password }));
    return this.read(session);
  }

  /** Sign out (REQ-AU-034). The account is forgotten whatever the backend answers. */
  async signOut(): Promise<void> {
    try {
      await firstValueFrom(this.api.signOut());
    } catch {
      // Already signed out on the server, or unreachable: the user is signed out here anyway.
    } finally {
      this.clear();
    }
  }

  /**
   * Change the password (REQ-AU-028). Rejects with the `HttpErrorResponse` on refusal. A
   * change that worked also removes "must change password" (REQ-AD-022).
   */
  async changePassword(currentPassword: string, newPassword: string): Promise<void> {
    await firstValueFrom(
      this.api.changePassword({ current_password: currentPassword, new_password: newPassword }),
    );
    this.mustChange.set(false);
  }

  /** The backend refused a request until the password is changed (REQ-AD-021). */
  passwordChangeRequired(): void {
    this.mustChange.set(true);
  }

  /**
   * The backend refused an Administration request: the role is gone (REQ-AD-088). The link
   * disappears at once and the session is read again, so the app shows what the server says.
   */
  administratorRoleTakenBack(): void {
    this.administrator.set(false);
    this.roleNote.set(true);
    // A failure here changes nothing: the next request tells (401 is handled by the interceptor).
    this.loadSession().catch(() => undefined);
  }

  dismissRoleTakenBack(): void {
    this.roleNote.set(false);
  }

  /** Forget the account after the backend reported that the session has ended (REQ-AU-032). */
  clear(): void {
    this.current.set(null);
    this.administrator.set(false);
    this.mustChange.set(false);
    this.roleNote.set(false);
  }

  private read(session: Session): AccountView {
    this.current.set(session.account);
    this.administrator.set(session.is_administrator === true);
    this.mustChange.set(session.must_change_password === true);
    return session.account;
  }
}
