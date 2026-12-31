import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import type { components } from './schema';

/** Schemas of the backend API, generated from backend/openapi.json (`npm run api:generate`). */
export type ApiSchemas = components['schemas'];

/** Mesh view (spec 009). */
export type MeshViewDto = ApiSchemas['MeshView'];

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
   * `duplicateSetup`: an independent copy with the same geometry and inputs. Without a name
   * the copy is called "<name> copy", or "<name> copy 2" … when that is in use (REQ-SI-006).
   */
  duplicateSetup(setupId: string, name?: string): Observable<ApiSchemas['SetupDetail']> {
    return this.http.post<ApiSchemas['SetupDetail']>(
      `${setupPath(setupId)}/duplicate`,
      name === undefined ? {} : { name },
    );
  }

  /**
   * `dismissGeometryImport`: removes a failed upload; the geometry, parts and inputs stay
   * (REQ-SI-105). 409 while the upload is still being processed (REQ-SI-106).
   */
  dismissGeometryImport(setupId: string): Observable<ApiSchemas['SetupDetail']> {
    return this.http.delete<ApiSchemas['SetupDetail']>(`${setupPath(setupId)}/geometry-import`);
  }

  /** `startSetupMesh`: 202 with mesh state generating (REQ-ME-001, REQ-ME-003). */
  startSetupMesh(setupId: string): Observable<MeshViewDto> {
    return this.http.post<MeshViewDto>(`${setupPath(setupId)}/mesh`, {});
  }

  /** `deleteSetupMesh` (REQ-ME-055). */
  deleteSetupMesh(setupId: string): Observable<void> {
    return this.http.delete<void>(`${setupPath(setupId)}/mesh`);
  }

  /** `dismissSetupMeshFailure` (REQ-ME-024). */
  dismissSetupMeshFailure(setupId: string): Observable<void> {
    return this.http.delete<void>(`${setupPath(setupId)}/mesh/failure`);
  }

  /** `getSetupMeshPreview`: surface-edge glTF (REQ-ME-040). */
  getSetupMeshPreview(setupId: string): Observable<ArrayBuffer> {
    return this.http.get(`${setupPath(setupId)}/mesh/preview`, { responseType: 'arraybuffer' });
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

  /**
   * `assignPartMaterial`: copies the library material's current values into the part. The
   * material the part already came from updates the copy (REQ-SI-045, REQ-SI-049).
   */
  assignPartMaterial(
    setupId: string,
    partId: string,
    materialId: string,
  ): Observable<ApiSchemas['PartView']> {
    return this.http.put<ApiSchemas['PartView']>(partMaterialPath(setupId, partId), {
      material_id: materialId,
    });
  }

  removePartMaterial(setupId: string, partId: string): Observable<ApiSchemas['PartView']> {
    return this.http.delete<ApiSchemas['PartView']>(partMaterialPath(setupId, partId));
  }

  // ---- Loads of a part (spec 003, user story 3) ----

  /** `setPartFixation`: replaces an earlier fixation; 409 names a moved direction (REQ-SI-054). */
  setPartFixation(
    setupId: string,
    partId: string,
    body: ApiSchemas['Fixation'],
  ): Observable<ApiSchemas['PartView']> {
    return this.http.put<ApiSchemas['PartView']>(loadPath(setupId, partId, 'fixation'), body);
  }

  removePartFixation(setupId: string, partId: string): Observable<ApiSchemas['PartView']> {
    return this.http.delete<ApiSchemas['PartView']>(loadPath(setupId, partId, 'fixation'));
  }

  /** `setPartMovement`: replaces an earlier movement; 409 names a fixed direction (REQ-SI-054). */
  setPartMovement(
    setupId: string,
    partId: string,
    body: ApiSchemas['Movement'],
  ): Observable<ApiSchemas['PartView']> {
    return this.http.put<ApiSchemas['PartView']>(loadPath(setupId, partId, 'movement'), body);
  }

  removePartMovement(setupId: string, partId: string): Observable<ApiSchemas['PartView']> {
    return this.http.delete<ApiSchemas['PartView']>(loadPath(setupId, partId, 'movement'));
  }

  setPartForce(
    setupId: string,
    partId: string,
    body: ApiSchemas['Force'],
  ): Observable<ApiSchemas['PartView']> {
    return this.http.put<ApiSchemas['PartView']>(loadPath(setupId, partId, 'force'), body);
  }

  removePartForce(setupId: string, partId: string): Observable<ApiSchemas['PartView']> {
    return this.http.delete<ApiSchemas['PartView']>(loadPath(setupId, partId, 'force'));
  }

  // ---- Contacts (spec 003, user story 4) ----

  /** `createContact`: 409 when the two parts already have a contact (REQ-SI-061). */
  createContact(
    setupId: string,
    body: ApiSchemas['ContactInput'],
  ): Observable<ApiSchemas['ContactView']> {
    return this.http.post<ApiSchemas['ContactView']>(`${setupPath(setupId)}/contacts`, body);
  }

  updateContact(
    setupId: string,
    contactId: string,
    frictionCoefficient: number,
  ): Observable<ApiSchemas['ContactView']> {
    return this.http.patch<ApiSchemas['ContactView']>(contactPath(setupId, contactId), {
      friction_coefficient: frictionCoefficient,
    });
  }

  deleteContact(setupId: string, contactId: string): Observable<void> {
    return this.http.delete<void>(contactPath(setupId, contactId));
  }

  // ---- Material library (spec 003, user story 2) ----

  /** `listMaterials`: predefined materials first, then by name (REQ-SI-030). */
  listMaterials(): Observable<ApiSchemas['MaterialView'][]> {
    return this.http.get<ApiSchemas['MaterialView'][]>(MATERIALS_PATH);
  }

  createMaterial(body: ApiSchemas['MaterialInput']): Observable<ApiSchemas['MaterialView']> {
    return this.http.post<ApiSchemas['MaterialView']>(MATERIALS_PATH, body);
  }

  /** `updateMaterial`: replaces all values; parts that use the material keep their copy. */
  updateMaterial(
    materialId: string,
    body: ApiSchemas['MaterialInput'],
  ): Observable<ApiSchemas['MaterialView']> {
    return this.http.put<ApiSchemas['MaterialView']>(materialPath(materialId), body);
  }

  deleteMaterial(materialId: string): Observable<void> {
    return this.http.delete<void>(materialPath(materialId));
  }

  /** `copyMaterial`: an editable copy of any material, predefined ones included. */
  copyMaterial(materialId: string): Observable<ApiSchemas['MaterialView']> {
    return this.http.post<ApiSchemas['MaterialView']>(`${materialPath(materialId)}/copy`, null);
  }

  /** `estimateNeoHookeFromHardness`: fixed formula, nothing is stored (REQ-SI-041). */
  estimateNeoHookeFromHardness(shoreA: number): Observable<ApiSchemas['HardnessEstimate']> {
    return this.http.post<ApiSchemas['HardnessEstimate']>(
      `${MATERIALS_PATH}/estimate-from-hardness`,
      { shore_a: shoreA },
    );
  }

  // ---- Administration (spec 013): every call needs the administrator role (REQ-AD-007) ----

  /** `adminListAccounts`: all accounts with their state, ordered by sign-in name (REQ-AD-010). */
  adminListAccounts(): Observable<ApiSchemas['AdminAccountView'][]> {
    return this.http.get<ApiSchemas['AdminAccountView'][]>(ADMIN_ACCOUNTS_PATH);
  }

  /** `adminCreateAccount`: 409 for a sign-in name in use, 422 for a broken rule (REQ-AD-011). */
  adminCreateAccount(
    body: ApiSchemas['AdminCreateAccountRequest'],
  ): Observable<ApiSchemas['AdminAccountView']> {
    return this.http.post<ApiSchemas['AdminAccountView']>(ADMIN_ACCOUNTS_PATH, body);
  }

  /** `adminSetTemporaryPassword`: ends the account's sessions; 409 for the own account (REQ-AD-012). */
  adminSetTemporaryPassword(
    accountId: string,
    body: ApiSchemas['AdminTemporaryPasswordRequest'],
  ): Observable<ApiSchemas['AdminAccountView']> {
    return this.http.put<ApiSchemas['AdminAccountView']>(
      `${adminAccountPath(accountId)}/temporary-password`,
      body,
    );
  }

  /** `adminDeactivateAccount`: 409 for the own account and the last administrator (REQ-AD-013). */
  adminDeactivateAccount(accountId: string): Observable<ApiSchemas['AdminAccountView']> {
    return this.http.post<ApiSchemas['AdminAccountView']>(
      `${adminAccountPath(accountId)}/deactivate`,
      null,
    );
  }

  adminReactivateAccount(accountId: string): Observable<ApiSchemas['AdminAccountView']> {
    return this.http.post<ApiSchemas['AdminAccountView']>(
      `${adminAccountPath(accountId)}/reactivate`,
      null,
    );
  }

  /** `adminGrantAdministrator`: 409 for a deactivated account (REQ-AD-003). */
  adminGrantAdministrator(accountId: string): Observable<ApiSchemas['AdminAccountView']> {
    return this.http.put<ApiSchemas['AdminAccountView']>(
      `${adminAccountPath(accountId)}/administrator`,
      null,
    );
  }

  /** `adminRevokeAdministrator`: 409 when no active administrator would remain (REQ-AD-004). */
  adminRevokeAdministrator(accountId: string): Observable<ApiSchemas['AdminAccountView']> {
    return this.http.delete<ApiSchemas['AdminAccountView']>(
      `${adminAccountPath(accountId)}/administrator`,
    );
  }

  /** `adminOwnershipOverview`: the items without an active owner, by owner (REQ-AD-033). */
  adminOwnershipOverview(): Observable<ApiSchemas['OwnershipOverview']> {
    return this.http.get<ApiSchemas['OwnershipOverview']>(ADMIN_OWNERSHIP_PATH);
  }

  /** `adminPreviewTransfer`: how many items a transfer contains; changes nothing (REQ-AD-031). */
  adminPreviewTransfer(
    body: ApiSchemas['TransferSelection'],
  ): Observable<ApiSchemas['TransferCounts']> {
    return this.http.post<ApiSchemas['TransferCounts']>(
      `${ADMIN_OWNERSHIP_PATH}/transfers/preview`,
      body,
    );
  }

  /**
   * `adminTransferOwnership`: 409 for a source with an active owner, the own account or a
   * deactivated account as the new owner (REQ-AD-030, REQ-AD-032, REQ-AD-035).
   */
  adminTransferOwnership(
    body: ApiSchemas['TransferSelection'],
  ): Observable<ApiSchemas['TransferCounts']> {
    return this.http.post<ApiSchemas['TransferCounts']>(`${ADMIN_OWNERSHIP_PATH}/transfers`, body);
  }

  /**
   * `adminListRecord`: one page of the administration record, newest first. `cursor` is the
   * `next_cursor` of the page before (REQ-AD-062).
   */
  adminListRecord(cursor?: string | null): Observable<ApiSchemas['RecordPage']> {
    return this.http.get<ApiSchemas['RecordPage']>(`${ADMIN_PATH}/record`, {
      params: cursor ? { cursor } : {},
    });
  }
}

const SETUPS_PATH = '/api/v1/setups';
const MATERIALS_PATH = '/api/v1/materials';
const ADMIN_PATH = '/api/v1/admin';
const ADMIN_ACCOUNTS_PATH = `${ADMIN_PATH}/accounts`;
const ADMIN_OWNERSHIP_PATH = `${ADMIN_PATH}/ownership`;

function adminAccountPath(accountId: string): string {
  return `${ADMIN_ACCOUNTS_PATH}/${encodeURIComponent(accountId)}`;
}

/** True for the URL of an Administration operation (spec 013), as this client requests it. */
export function isAdminPath(url: string): boolean {
  return url.startsWith(`${ADMIN_PATH}/`);
}

/**
 * IDs can come from the page URL, which the router decodes, so they are encoded here:
 * an ID like `../auth/session` must not reach another API path (REQ-SI-091).
 */
function setupPath(setupId: string): string {
  return `${SETUPS_PATH}/${encodeURIComponent(setupId)}`;
}

function partMaterialPath(setupId: string, partId: string): string {
  return `${setupPath(setupId)}/parts/${encodeURIComponent(partId)}/material`;
}

function loadPath(
  setupId: string,
  partId: string,
  kind: 'fixation' | 'movement' | 'force',
): string {
  return `${setupPath(setupId)}/parts/${encodeURIComponent(partId)}/${kind}`;
}

function contactPath(setupId: string, contactId: string): string {
  return `${setupPath(setupId)}/contacts/${encodeURIComponent(contactId)}`;
}

function materialPath(materialId: string): string {
  return `${MATERIALS_PATH}/${encodeURIComponent(materialId)}`;
}

/** Sign-in, current session and sign-out share one path; the method tells them apart. */
export const SESSION_PATH = '/api/v1/auth/session';
