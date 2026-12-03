import { HttpErrorResponse } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { ApiClient, ApiSchemas } from '../api/api-client';

export type AccountView = ApiSchemas['AccountView'];

/**
 * Who is signed in (research R10). The session itself is an HttpOnly cookie handled by the
 * browser; nothing is kept in localStorage or sessionStorage (REQ-AU-025).
 */
@Injectable({ providedIn: 'root' })
export class AuthService {
  private readonly api = inject(ApiClient);
  private readonly current = signal<AccountView | null>(null);
  private pending: Promise<AccountView | null> | null = null;

  /** The signed-in account, or `null` while signed out or not known yet. */
  readonly account = this.current.asReadonly();

  /**
   * Ask the backend whether a session exists (REQ-AU-015). Resolves to the account or `null`
   * on 401; rejects on any other error. Concurrent callers share one request.
   */
  loadSession(): Promise<AccountView | null> {
    this.pending ??= firstValueFrom(this.api.getSession())
      .then(
        (session) => {
          this.current.set(session.account);
          return session.account;
        },
        (error: unknown) => {
          if (error instanceof HttpErrorResponse && error.status === 401) {
            this.current.set(null);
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
    this.current.set(session.account);
    return session.account;
  }

  /** Sign out (REQ-AU-034). The account is forgotten whatever the backend answers. */
  async signOut(): Promise<void> {
    try {
      await firstValueFrom(this.api.signOut());
    } catch {
      // Already signed out on the server, or unreachable: the user is signed out here anyway.
    } finally {
      this.current.set(null);
    }
  }

  /** Change the password (REQ-AU-028). Rejects with the `HttpErrorResponse` on refusal. */
  async changePassword(currentPassword: string, newPassword: string): Promise<void> {
    await firstValueFrom(
      this.api.changePassword({ current_password: currentPassword, new_password: newPassword }),
    );
  }

  /** Forget the account after the backend reported that the session has ended (REQ-AU-032). */
  clear(): void {
    this.current.set(null);
  }
}
