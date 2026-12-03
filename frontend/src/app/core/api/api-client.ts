import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import type { components } from './schema';

/** Schemas of the backend API, generated from backend/openapi.json (`npm run api:generate`). */
export type ApiSchemas = components['schemas'];

/**
 * The only place that knows API paths (ADR-009). Requests go to `/api/…` on the app's own
 * origin; nginx (production) or proxy.conf.json (`ng serve`) forwards them to the backend.
 * Types come from the generated schema, so a breaking backend change fails the build.
 */
@Injectable({ providedIn: 'root' })
export class ApiClient {
  private readonly http = inject(HttpClient);

  getHealth(): Observable<ApiSchemas['HealthReport']> {
    return this.http.get<ApiSchemas['HealthReport']>('/api/v1/health');
  }

  /** `getSession`: the signed-in account, or a 401 while signed out (REQ-AU-015). */
  getSession(): Observable<ApiSchemas['SessionView']> {
    return this.http.get<ApiSchemas['SessionView']>(SESSION_PATH);
  }

  /** `signIn`: the browser stores the HttpOnly session cookie from the response (REQ-AU-025). */
  signIn(body: ApiSchemas['SignInRequest']): Observable<ApiSchemas['SessionView']> {
    return this.http.post<ApiSchemas['SessionView']>(SESSION_PATH, body);
  }

  /** `signOut`: ends this session on the server; the response clears the cookie (REQ-AU-034). */
  signOut(): Observable<void> {
    return this.http.delete<void>(SESSION_PATH);
  }

  /** `changePassword`: 204, or 403 for a wrong current password, 422 for a broken rule. */
  changePassword(body: ApiSchemas['ChangePasswordRequest']): Observable<void> {
    return this.http.post<void>('/api/v1/auth/password', body);
  }

  // ---- Setups, geometry and parts (spec 003) ----

  listSetups(): Observable<ApiSchemas['SetupSummary'][]> {
    return this.http.get<ApiSchemas['SetupSummary'][]>(SETUPS_PATH);
  }

  createSetup(name: string): Observable<ApiSchemas['SetupDetail']> {
    return this.http.post<ApiSchemas['SetupDetail']>(SETUPS_PATH, { name });
  }

  getSetup(setupId: string): Observable<ApiSchemas['SetupDetail']> {
    return this.http.get<ApiSchemas['SetupDetail']>(setupPath(setupId));
  }

  renameSetup(setupId: string, name: string): Observable<ApiSchemas['SetupDetail']> {
    return this.http.patch<ApiSchemas['SetupDetail']>(setupPath(setupId), { name });
  }

  deleteSetup(setupId: string): Observable<void> {
    return this.http.delete<void>(setupPath(setupId));
  }

  /**
   * `uploadSetupGeometry`: 202 with the setup in state "processing". `replace` confirms that
   * an existing geometry and everything entered for its parts may be discarded (REQ-SI-018).
   */
  uploadSetupGeometry(
    setupId: string,
    file: File,
    replace: boolean,
  ): Observable<ApiSchemas['SetupDetail']> {
    const body = new FormData();
    body.append('file', file);
    return this.http.post<ApiSchemas['SetupDetail']>(`${setupPath(setupId)}/geometry`, body, {
      params: replace ? { replace: 'true' } : {},
    });
  }

  /** `getGeometryPreview`: the display model as a binary glTF file (REQ-SI-024). */
  getGeometryPreview(geometryId: string): Observable<ArrayBuffer> {
    return this.http.get(`/api/v1/geometries/${encodeURIComponent(geometryId)}/preview`, {
      responseType: 'arraybuffer',
    });
  }

  updatePart(
    setupId: string,
    partId: string,
    change: ApiSchemas['PartUpdate'],
  ): Observable<ApiSchemas['PartView']> {
    return this.http.patch<ApiSchemas['PartView']>(
      `${setupPath(setupId)}/parts/${encodeURIComponent(partId)}`,
      change,
    );
  }
}

const SETUPS_PATH = '/api/v1/setups';

/**
 * IDs can come from the page URL, which the router decodes, so they are encoded here:
 * an ID like `../auth/session` must not reach another API path (REQ-SI-091).
 */
function setupPath(setupId: string): string {
  return `${SETUPS_PATH}/${encodeURIComponent(setupId)}`;
}

/** Sign-in, current session and sign-out share one path; the method tells them apart. */
export const SESSION_PATH = '/api/v1/auth/session';
