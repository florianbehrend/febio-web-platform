import { DestroyRef, Injectable, computed, inject, signal } from '@angular/core';
import { Observable, firstValueFrom } from 'rxjs';
import { ApiClient } from '../../core/api/api-client';
import type { ApiSchemas } from '../../core/api/api-client';
import { FormErrors, isForbidden, isNotFound, toFormErrors } from '../../core/api/problem';

export type SetupDetail = ApiSchemas['SetupDetail'];
export type Part = ApiSchemas['PartView'];
export type Contact = ApiSchemas['ContactView'];
export type LoadState = 'loading' | 'loaded' | 'not-found' | 'error';

/** How often the setup is read again while its geometry is being processed (REQ-SI-014). */
export const POLL_INTERVAL_MS = 1000;

/** A save that waits for the running ones. */
interface Queued {
  run: () => Promise<FormErrors | null>;
  done: (errors: FormErrors | null) => void;
}

/**
 * State of the one setup that is open in the workspace (contracts/ui-screens.md).
 * Provided by the workspace component, so it lives and ends with it.
 */
@Injectable()
export class SetupStore {
  private readonly api = inject(ApiClient);
  private setupId: string | null = null;
  private pollTimer: ReturnType<typeof setTimeout> | null = null;
  private destroyed = false;

  private readonly detail = signal<SetupDetail | null>(null);
  private readonly state = signal<LoadState>('loading');
  private readonly selected = signal<string | null>(null);
  private readonly selectedContact = signal<string | null>(null);
  private readonly pending = signal(0);
  private readonly sending = signal(0);
  /** Saves that wait for the running ones, in the order they were asked for (REQ-SI-094). */
  private readonly queue = new Map<string, Queued>();

  readonly setup = this.detail.asReadonly();
  readonly loadState = this.state.asReadonly();
  readonly selectedPartId = this.selected.asReadonly();
  /** The contact a readiness finding led to, until a part is selected (REQ-SI-087). */
  readonly selectedContactId = this.selectedContact.asReadonly();
  readonly saving = computed(() => this.pending() > 0);
  /** A geometry file is being sent; false during every other save (REQ-SI-107). */
  readonly uploading = computed(() => this.sending() > 0);
  readonly parts = computed(() => this.detail()?.parts ?? []);
  readonly contacts = computed(() => this.detail()?.contacts ?? []);
  /** Inputs that refer to parts are offered only while there is a geometry (REQ-SI-027). */
  readonly partsEnabled = computed(() => this.detail()?.geometry != null);
  /**
   * The user may look at the setup but not change it (REQ-OW-033): it belongs to someone
   * else or to no one. Also true while nothing is loaded.
   */
  readonly readOnly = computed(() => this.detail()?.may_change !== true);
  readonly processing = computed(() => this.detail()?.geometry_import?.status === 'processing');
  /** The reason of a failed import, or null (REQ-SI-016). */
  readonly importFailure = computed(() => {
    const pendingImport = this.detail()?.geometry_import;
    return pendingImport?.status === 'failed' ? (pendingImport.error_message ?? '') : null;
  });
  readonly selectedBodyId = computed(
    () => this.parts().find((p) => p.part_id === this.selected())?.body_id ?? null,
  );

  constructor() {
    inject(DestroyRef).onDestroy(() => {
      this.destroyed = true;
      this.stopPolling();
    });
  }

  /** Open a setup; replaces whatever was open before. */
  load(setupId: string): void {
    this.stopPolling();
    this.setupId = setupId;
    this.detail.set(null);
    this.selected.set(null);
    this.selectedContact.set(null);
    this.hiddenBodyIds.set([]);
    this.mode.set('geometry');
    this.state.set('loading');
    this.read(false);
  }

  /** Read the open setup again. */
  refresh(): void {
    this.read(false);
  }

  select(partId: string): void {
    this.selected.set(partId);
    this.selectedContact.set(null);
  }

  /** Mark a contact, and in the preview the first of its two parts in part order. */
  selectContact(contactId: string): void {
    const contact = this.contacts().find((c) => c.contact_id === contactId);
    const first = this.parts().find(
      (p) => p.part_id === contact?.part_a_id || p.part_id === contact?.part_b_id,
    );
    this.selected.set(first?.part_id ?? null);
    this.selectedContact.set(contact ? contactId : null);
  }

  /** Select the part shown by a body of the preview; an unknown body clears the selection. */
  selectBody(bodyId: string): void {
    this.selected.set(this.parts().find((p) => p.body_id === bodyId)?.part_id ?? null);
    this.selectedContact.set(null);
  }

  clearSelection(): void {
    this.selected.set(null);
    this.selectedContact.set(null);
  }

  renameSetup(name: string): Promise<FormErrors | null> {
    return this.change(this.api.renameSetup(this.id(), name), (setup) => this.show(setup));
  }

  async upload(file: File, replace: boolean): Promise<FormErrors | null> {
    const request = this.api.uploadSetupGeometry(this.id(), file, replace);
    this.sending.update((n) => n + 1);
    try {
      return await this.change(request, (setup) => this.show(setup));
    } finally {
      this.sending.update((n) => n - 1);
    }
  }

  /** Remove a failed upload; the setup keeps its geometry and inputs (REQ-SI-105). */
  dismissImport(): Promise<FormErrors | null> {
    return this.change(this.api.dismissGeometryImport(this.id()), (setup) => this.show(setup));
  }

  /** The readiness report names parts, so the setup is read again after a rename. */
  renamePart(partId: string, name: string): Promise<FormErrors | null> {
    return this.changePart(this.api.updatePart(this.id(), partId, { name }));
  }

  /**
   * Set the maximum mesh size of a part in mm (REQ-SI-071). During another save it waits
   * its turn (REQ-SI-094); resolves to null as well when a later size replaced it.
   */
  setMeshSize(partId: string, maxMeshSizeMm: number): Promise<FormErrors | null> {
    // Built now, for the setup that is open now, also when it is sent later.
    const request = this.api.updatePart(this.id(), partId, { max_mesh_size_mm: maxMeshSizeMm });
    return this.inTurn(`mesh:${partId}`, () => this.changePart(request));
  }

  /** The field has its saved value again: a size that still waits is not sent. */
  keepMeshSize(partId: string): void {
    this.forget(`mesh:${partId}`);
  }

  /** Assign a library material; the same material again takes its current values. */
  assignMaterial(partId: string, materialId: string): Promise<FormErrors | null> {
    return this.changePart(this.api.assignPartMaterial(this.id(), partId, materialId));
  }

  removeMaterial(partId: string): Promise<FormErrors | null> {
    return this.changePart(this.api.removePartMaterial(this.id(), partId));
  }

  /** Fix the part in the given directions; replaces an earlier fixation (REQ-SI-050). */
  setFixation(partId: string, fixation: ApiSchemas['Fixation']): Promise<FormErrors | null> {
    return this.changePart(this.api.setPartFixation(this.id(), partId, fixation));
  }

  removeFixation(partId: string): Promise<FormErrors | null> {
    return this.changePart(this.api.removePartFixation(this.id(), partId));
  }

  setMovement(partId: string, movement: ApiSchemas['Movement']): Promise<FormErrors | null> {
    return this.changePart(this.api.setPartMovement(this.id(), partId, movement));
  }

  removeMovement(partId: string): Promise<FormErrors | null> {
    return this.changePart(this.api.removePartMovement(this.id(), partId));
  }

  setForce(partId: string, force: ApiSchemas['Force']): Promise<FormErrors | null> {
    return this.changePart(this.api.setPartForce(this.id(), partId, force));
  }

  removeForce(partId: string): Promise<FormErrors | null> {
    return this.changePart(this.api.removePartForce(this.id(), partId));
  }

  createContact(input: ApiSchemas['ContactInput']): Promise<FormErrors | null> {
    return this.change(this.api.createContact(this.id(), input), (created) =>
      this.changeContacts((contacts) => [...contacts, created]),
    );
  }

  /** Change the friction of a contact. During another save it waits its turn (REQ-SI-094). */
  updateContact(contactId: string, frictionCoefficient: number): Promise<FormErrors | null> {
    const request = this.api.updateContact(this.id(), contactId, frictionCoefficient);
    return this.inTurn(`contact:${contactId}`, () =>
      this.change(request, (changed) =>
        this.changeContacts((contacts) =>
          contacts.map((c) => (c.contact_id === changed.contact_id ? changed : c)),
        ),
      ),
    );
  }

  /** The field has its saved value again: a friction that still waits is not sent. */
  keepFriction(contactId: string): void {
    this.forget(`contact:${contactId}`);
  }

  deleteContact(contactId: string): Promise<FormErrors | null> {
    return this.change(this.api.deleteContact(this.id(), contactId), () =>
      this.changeContacts((contacts) => contacts.filter((c) => c.contact_id !== contactId)),
    );
  }

  /** Show the changed contacts at once, then read the setup again: its readiness may differ. */
  private changeContacts(apply: (contacts: Contact[]) => Contact[]): void {
    this.detail.update((setup) => setup && { ...setup, contacts: apply(setup.contacts ?? []) });
    this.refresh();
  }

  /** Show the changed part at once, then read the setup again: its readiness may differ. */
  private changePart(request: Observable<Part>): Promise<FormErrors | null> {
    return this.change(request, (changed) => {
      this.replacePart(changed);
      this.refresh();
    });
  }

  private replacePart(changed: Part): void {
    this.detail.update(
      (setup) =>
        setup && {
          ...setup,
          parts: setup.parts.map((p) => (p.part_id === changed.part_id ? changed : p)),
        },
    );
  }

  private id(): string {
    if (this.setupId === null) {
      throw new Error('No setup is open.');
    }
    return this.setupId;
  }

  /**
   * Run a save now, or after the running ones (REQ-SI-094). A later save with the same key
   * replaces one that still waits. The queue belongs to the store, so a save that waits is
   * still sent when the user has gone on to another step.
   */
  private inTurn(key: string, run: () => Promise<FormErrors | null>): Promise<FormErrors | null> {
    if (!this.saving() && this.queue.size === 0) {
      return run();
    }
    this.forget(key);
    return new Promise((resolve) => this.queue.set(key, { run, done: resolve }));
  }

  private forget(key: string): void {
    this.queue.get(key)?.done(null);
    this.queue.delete(key);
  }

  /** End every save that waits, without sending it, with the given answer. */
  private dropQueued(answer: FormErrors): void {
    const waiting = [...this.queue.values()];
    this.queue.clear();
    waiting.forEach((queued) => queued.done(answer));
  }

  private runNext(): void {
    const next = this.queue.entries().next();
    if (this.saving() || next.done) {
      return;
    }
    const [key, queued] = next.value;
    this.queue.delete(key);
    void queued.run().then(queued.done);
  }

  /** Run a change; resolves to null on success or to the messages to show. */
  private async change<T>(
    request: Observable<T>,
    apply: (result: T) => void,
  ): Promise<FormErrors | null> {
    this.pending.update((n) => n + 1);
    try {
      apply(await firstValueFrom(request));
      return null;
    } catch (error) {
      if (isForbidden(error)) {
        // Ownership has moved: read the setup again, so the screen becomes read-only, and
        // send none of the saves that wait: each would be refused the same way (REQ-OW-034).
        const refused = { ...toFormErrors(error), forbidden: true };
        this.dropQueued(refused);
        this.refresh();
        return refused;
      }
      return toFormErrors(error);
    } finally {
      this.pending.update((n) => n - 1);
      this.runNext();
    }
  }

  private read(polling: boolean): void {
    const setupId = this.id();
    this.api.getSetup(setupId).subscribe({
      next: (setup) => {
        if (setupId === this.setupId && !this.destroyed) {
          this.show(setup);
        }
      },
      error: (error: unknown) => {
        if (setupId !== this.setupId || this.destroyed) {
          return;
        }
        if (polling) {
          // A failed poll leaves the screen as it is; the next one may succeed.
          this.schedulePoll();
        } else {
          this.state.set(isNotFound(error) ? 'not-found' : 'error');
        }
      },
    });
  }

  private show(setup: SetupDetail): void {
    this.detail.set(setup);
    this.state.set('loaded');
    if (!setup.mesh?.preview_available) {
      this.mode.set('geometry');
    }
    if (!setup.parts.some((p) => p.part_id === this.selected())) {
      this.selected.set(null);
    }
    if (!(setup.contacts ?? []).some((c) => c.contact_id === this.selectedContact())) {
      this.selectedContact.set(null);
    }
    this.stopPolling();
    if (
      setup.geometry_import?.status === 'processing' ||
      setup.mesh?.state === 'generating' ||
      setup.geometry_analysis?.state === 'pending'
    ) {
      this.schedulePoll();
    }
  }

  /**
   * Start mesh generation (REQ-ME-001); polls while generating or while geometry analysis
   * is pending (REQ-ME-064).
   */
  async startMesh(): Promise<FormErrors | null> {
    const refused = await this.change(this.api.startSetupMesh(this.id()), () => this.refresh());
    if (refused && !refused.forbidden) {
      // A refused start may have submitted the geometry analysis again (REQ-ME-016).
      this.refresh();
    }
    return refused;
  }

  deleteMesh(): Promise<FormErrors | null> {
    return this.change(this.api.deleteSetupMesh(this.id()), () => this.refresh());
  }

  dismissMeshFailure(): Promise<FormErrors | null> {
    return this.change(this.api.dismissSetupMeshFailure(this.id()), () => this.refresh());
  }

  /** Body IDs hidden in the 3D mesh view (REQ-ME-042). */
  readonly hiddenBodyIds = signal<readonly string[]>([]);

  togglePartVisibility(bodyId: string): void {
    const current = this.hiddenBodyIds();
    this.hiddenBodyIds.set(
      current.includes(bodyId) ? current.filter((id) => id !== bodyId) : [...current, bodyId],
    );
  }

  /** Geometry solids vs mesh edges in the shared viewer (REQ-ME-040). */
  private readonly mode = signal<'geometry' | 'mesh'>('geometry');
  readonly previewMode = this.mode.asReadonly();

  /** The mesh view only while the setup has a mesh preview to show. */
  setPreviewMode(mode: 'geometry' | 'mesh'): void {
    this.mode.set(mode === 'mesh' && this.detail()?.mesh?.preview_available ? 'mesh' : 'geometry');
  }

  private schedulePoll(): void {
    this.stopPolling();
    this.pollTimer = setTimeout(() => {
      this.pollTimer = null;
      this.read(true);
    }, POLL_INTERVAL_MS);
  }

  private stopPolling(): void {
    if (this.pollTimer !== null) {
      clearTimeout(this.pollTimer);
      this.pollTimer = null;
    }
  }
}
