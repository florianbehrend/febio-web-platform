import { DestroyRef, Injectable, computed, inject, signal } from '@angular/core';
import { Observable, firstValueFrom, tap } from 'rxjs';
import { ApiClient } from '../../core/api/api-client';
import type { ApiSchemas, Versioned } from '../../core/api/api-client';
import {
  FormErrors,
  StaleVersion,
  isForbidden,
  isNotFound,
  toFormErrors,
} from '../../core/api/problem';

export type SetupDetail = ApiSchemas['SetupDetail'];
export type Part = ApiSchemas['PartView'];
export type Contact = ApiSchemas['ContactView'];
export type LoadState = 'loading' | 'loaded' | 'not-found' | 'error';

/** How often the setup is read again while its geometry is being processed (REQ-SI-014). */
export const POLL_INTERVAL_MS = 1000;

/** Shown in the banner when the setup cannot be read again (REQ-GR-075). */
export const RELOAD_FAILED_MESSAGE = 'The setup could not be loaded. Try again.';

/** A save that waits for the one before it. */
interface Queued {
  setupId: string;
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
  private readonly stale = signal<FormErrors | null>(null);
  private readonly reloadCount = signal(0);
  /**
   * Saves that wait for the one before them, in the order they were asked for (REQ-SI-094,
   * REQ-GR-083). Only one save runs at a time, because each names the version the one before
   * it made.
   */
  private readonly queue = new Map<string, Queued>();
  private queued = 0;
  /** The last known version by setup: a save that waits can outlast the setup being open. */
  private readonly versions = new Map<string, number>();
  /** Raised when the setup was changed here: an answer read before that is out of date. */
  private epoch = 0;

  readonly setup = this.detail.asReadonly();
  readonly loadState = this.state.asReadonly();
  readonly selectedPartId = this.selected.asReadonly();
  /** The contact a readiness finding led to, until a part is selected (REQ-SI-087). */
  readonly selectedContactId = this.selectedContact.asReadonly();
  /**
   * Who changed the setup in the meantime, after a save was refused for its version
   * (REQ-GR-075). Until `reload()` nothing is saved or read, so what the user typed stays.
   */
  readonly staleVersion = computed<StaleVersion | null>(() => this.stale()?.stale ?? null);
  /** Raised by each `reload()`: the open step starts anew, without the values typed before. */
  readonly reloads = this.reloadCount.asReadonly();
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
    this.epoch += 1;
    this.stale.set(null);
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

  /**
   * Discard what was typed and show the setup as it is now, after a save was refused for its
   * version (REQ-GR-075). Resolves to null, or to the message to show: then nothing changed.
   */
  async reload(): Promise<string | null> {
    const setupId = this.id();
    let setup: SetupDetail | null = null;
    try {
      setup = await firstValueFrom(this.api.getSetup(setupId));
    } catch (error) {
      if (!isNotFound(error)) {
        return RELOAD_FAILED_MESSAGE;
      }
    }
    if (setupId !== this.setupId || this.destroyed) {
      return null;
    }
    this.stale.set(null);
    this.reloadCount.update((n) => n + 1);
    if (setup) {
      this.show(setup);
    } else {
      this.state.set('not-found');
    }
    return null;
  }

  /**
   * The version this screen holds: the one that a refused save named, so the changes made in
   * between are those after it (REQ-CH-074).
   */
  heldVersion(): number {
    return this.versions.get(this.id()) ?? 0;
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
    const setupId = this.id();
    return this.save(
      (version) => this.api.renameSetup(setupId, version, name),
      (setup) => this.show(setup),
    );
  }

  async upload(file: File, replace: boolean): Promise<FormErrors | null> {
    const setupId = this.id();
    this.sending.update((n) => n + 1);
    try {
      return await this.save(
        (version) => this.api.uploadSetupGeometry(setupId, version, file, replace),
        (setup) => this.show(setup),
      );
    } finally {
      this.sending.update((n) => n - 1);
    }
  }

  /** Remove a failed upload; the setup keeps its geometry and inputs (REQ-SI-105). */
  dismissImport(): Promise<FormErrors | null> {
    const setupId = this.id();
    return this.save(
      (version) => this.api.dismissGeometryImport(setupId, version),
      (setup) => this.show(setup),
    );
  }

  /** The readiness report names parts, so the setup is read again after a rename. */
  renamePart(partId: string, name: string): Promise<FormErrors | null> {
    return this.savePart((id, version) => this.api.updatePart(id, version, partId, { name }));
  }

  /**
   * Set the maximum mesh size of a part in mm (REQ-SI-071). During another save it waits
   * its turn (REQ-SI-094); resolves to null as well when a later size replaced it.
   */
  setMeshSize(partId: string, maxMeshSizeMm: number): Promise<FormErrors | null> {
    return this.savePart(
      (id, version) =>
        this.api.updatePart(id, version, partId, { max_mesh_size_mm: maxMeshSizeMm }),
      `mesh:${partId}`,
    );
  }

  /** The field has its saved value again: a size that still waits is not sent. */
  keepMeshSize(partId: string): void {
    this.forget(`mesh:${partId}`);
  }

  /** Assign a library material; the same material again takes its current values. */
  assignMaterial(partId: string, materialId: string): Promise<FormErrors | null> {
    return this.savePart((id, version) =>
      this.api.assignPartMaterial(id, version, partId, materialId),
    );
  }

  removeMaterial(partId: string): Promise<FormErrors | null> {
    return this.savePart((id, version) => this.api.removePartMaterial(id, version, partId));
  }

  /** Fix the part in the given directions; replaces an earlier fixation (REQ-SI-050). */
  setFixation(partId: string, fixation: ApiSchemas['Fixation']): Promise<FormErrors | null> {
    return this.savePart((id, version) => this.api.setPartFixation(id, version, partId, fixation));
  }

  removeFixation(partId: string): Promise<FormErrors | null> {
    return this.savePart((id, version) => this.api.removePartFixation(id, version, partId));
  }

  setMovement(partId: string, movement: ApiSchemas['Movement']): Promise<FormErrors | null> {
    return this.savePart((id, version) => this.api.setPartMovement(id, version, partId, movement));
  }

  removeMovement(partId: string): Promise<FormErrors | null> {
    return this.savePart((id, version) => this.api.removePartMovement(id, version, partId));
  }

  setForce(partId: string, force: ApiSchemas['Force']): Promise<FormErrors | null> {
    return this.savePart((id, version) => this.api.setPartForce(id, version, partId, force));
  }

  removeForce(partId: string): Promise<FormErrors | null> {
    return this.savePart((id, version) => this.api.removePartForce(id, version, partId));
  }

  createContact(input: ApiSchemas['ContactInput']): Promise<FormErrors | null> {
    const setupId = this.id();
    return this.save(
      (version) => this.api.createContact(setupId, version, input),
      (created) => this.changeContacts((contacts) => [...contacts, created]),
    );
  }

  /** Change the friction of a contact. During another save it waits its turn (REQ-SI-094). */
  updateContact(contactId: string, frictionCoefficient: number): Promise<FormErrors | null> {
    const setupId = this.id();
    return this.save(
      (version) => this.api.updateContact(setupId, version, contactId, frictionCoefficient),
      (changed) =>
        this.changeContacts((contacts) =>
          contacts.map((c) => (c.contact_id === changed.contact_id ? changed : c)),
        ),
      `contact:${contactId}`,
    );
  }

  /** The field has its saved value again: a friction that still waits is not sent. */
  keepFriction(contactId: string): void {
    this.forget(`contact:${contactId}`);
  }

  deleteContact(contactId: string): Promise<FormErrors | null> {
    const setupId = this.id();
    return this.save(
      (version) => this.api.deleteContact(setupId, version, contactId),
      () => this.changeContacts((contacts) => contacts.filter((c) => c.contact_id !== contactId)),
    );
  }

  /** Show the changed contacts at once, then read the setup again: its readiness may differ. */
  private changeContacts(apply: (contacts: Contact[]) => Contact[]): void {
    this.detail.update((setup) => setup && { ...setup, contacts: apply(setup.contacts ?? []) });
    this.refresh();
  }

  /** Show the changed part at once, then read the setup again: its readiness may differ. */
  private savePart(
    send: (setupId: string, version: number) => Observable<Versioned<Part>>,
    key?: string,
  ): Promise<FormErrors | null> {
    const setupId = this.id();
    return this.save(
      (version) => send(setupId, version),
      (changed) => {
        this.replacePart(changed);
        this.refresh();
      },
      key,
    );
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
   * Save a change of the setup that is open now, on the version of the answer before it
   * (REQ-GR-083). The request is built when it is sent, because only then that is known.
   */
  private save<T>(
    send: (version: number) => Observable<Versioned<T>>,
    apply: (body: T) => void,
    key?: string,
  ): Promise<FormErrors | null> {
    const setupId = this.id();
    return this.change(
      () =>
        send(this.versions.get(setupId) ?? 0).pipe(
          tap(({ version }) => {
            if (version !== null) {
              this.versions.set(setupId, version);
            }
          }),
        ),
      ({ body }) => apply(body),
      key,
    );
  }

  /**
   * Run a change now, or after the ones before it (REQ-SI-094). A later one with the same key
   * replaces one that still waits. The queue belongs to the store, so a change that waits is
   * still sent when the user has gone on to another step.
   */
  private change<T>(
    send: () => Observable<T>,
    apply: (result: T) => void,
    key = `change:${++this.queued}`,
  ): Promise<FormErrors | null> {
    const setupId = this.id();
    const refused = this.stale();
    if (refused) {
      // It would be refused as well: the user has to reload the setup first (REQ-GR-075).
      return Promise.resolve(refused);
    }
    const run = () => this.run(setupId, send, apply);
    if (!this.saving() && this.queue.size === 0) {
      return run();
    }
    this.forget(key);
    return new Promise((done) => this.queue.set(key, { setupId, run, done }));
  }

  private forget(key: string): void {
    this.queue.get(key)?.done(null);
    this.queue.delete(key);
  }

  /** End every change of the setup that waits, without sending it, with the given answer. */
  private dropQueued(setupId: string, answer: FormErrors): void {
    for (const [key, queued] of [...this.queue]) {
      if (queued.setupId === setupId) {
        this.queue.delete(key);
        queued.done(answer);
      }
    }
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
  private async run<T>(
    setupId: string,
    send: () => Observable<T>,
    apply: (result: T) => void,
  ): Promise<FormErrors | null> {
    this.pending.update((n) => n + 1);
    try {
      const result = await firstValueFrom(send());
      if (setupId === this.setupId) {
        this.epoch += 1;
        apply(result);
      }
      return null;
    } catch (error) {
      const refused = toFormErrors(error);
      if (isForbidden(error)) {
        // Ownership has moved: read the setup again, so the screen becomes read-only, and
        // send none of the saves that wait: each would be refused the same way (REQ-OW-034).
        refused.forbidden = true;
        this.dropQueued(setupId, refused);
        if (setupId === this.setupId) {
          this.refresh();
        }
      } else if (refused.stale) {
        // The saves that wait were made on the same old version (REQ-GR-083). Nothing is read
        // until the user asks for it, so that what they typed stays (REQ-GR-075).
        this.dropQueued(setupId, refused);
        if (setupId === this.setupId) {
          this.epoch += 1;
          this.stopPolling();
          this.stale.set(refused);
        }
      }
      return refused;
    } finally {
      this.pending.update((n) => n - 1);
      this.runNext();
    }
  }

  private read(polling: boolean): void {
    const setupId = this.id();
    const epoch = this.epoch;
    // An answer read before a change made here is dropped: the change reads the setup again.
    const outdated = () => setupId !== this.setupId || epoch !== this.epoch || this.destroyed;
    this.api.getSetup(setupId).subscribe({
      next: (setup) => {
        if (!outdated()) {
          this.show(setup);
        }
      },
      error: (error: unknown) => {
        if (outdated()) {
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
    this.versions.set(setup.setup_id, setup.version);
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
    const setupId = this.id();
    const refused = await this.change(
      () => this.api.startSetupMesh(setupId),
      () => this.refresh(),
    );
    if (refused && !refused.forbidden && !refused.stale && setupId === this.setupId) {
      // A refused start may have submitted the geometry analysis again (REQ-ME-016).
      this.refresh();
    }
    return refused;
  }

  deleteMesh(): Promise<FormErrors | null> {
    const setupId = this.id();
    return this.change(
      () => this.api.deleteSetupMesh(setupId),
      () => this.refresh(),
    );
  }

  dismissMeshFailure(): Promise<FormErrors | null> {
    const setupId = this.id();
    return this.change(
      () => this.api.dismissSetupMeshFailure(setupId),
      () => this.refresh(),
    );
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
