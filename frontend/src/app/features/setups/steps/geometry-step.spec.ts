import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { MATERIAL_ANIMATIONS } from '@angular/material/core';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { SetupStore } from '../setup.store';
import {
  PARTS,
  SETUP_ID,
  emptySetup,
  pendingImport,
  processingSetup,
  readySetup,
} from '../testing/setup-fixtures';
import { GeometryStep } from './geometry-step';

const URL = `/api/v1/setups/${SETUP_ID}`;

describe('GeometryStep', () => {
  let fixture: ComponentFixture<GeometryStep>;
  let http: HttpTestingController;
  let store: SetupStore;
  let el: HTMLElement;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        { provide: MATERIAL_ANIMATIONS, useValue: { animationsDisabled: true } },
        SetupStore,
      ],
    });
    http = TestBed.inject(HttpTestingController);
    store = TestBed.inject(SetupStore);
  });

  afterEach(() => {
    http.verify();
    TestBed.resetTestingModule(); // ends the store, so no poll timer outlives the test
  });

  async function open(setup = emptySetup()) {
    store.load(SETUP_ID);
    (await sent(URL)).flush(setup);
    fixture = TestBed.createComponent(GeometryStep);
    el = fixture.nativeElement as HTMLElement;
    await settle();
  }

  /** The request to `url`, once the component has sent it. */
  function sent(url: string) {
    return vi.waitFor(() => http.expectOne(url));
  }

  /** Lets promise chains and change detection finish. */
  async function settle() {
    await new Promise((resolve) => setTimeout(resolve));
    await fixture.whenStable();
    fixture.detectChanges();
  }

  function fileInput(): HTMLInputElement {
    return el.querySelector('input[type="file"]') as HTMLInputElement;
  }

  async function choose(name = 'seal.step') {
    const file = new File(['ISO-10303-21;'], name);
    Object.defineProperty(fileInput(), 'files', { value: [file], configurable: true });
    fileInput().dispatchEvent(new Event('change'));
    await settle();
    return file;
  }

  function overlayButton(label: string): HTMLButtonElement {
    const found = [...document.querySelectorAll('.cdk-overlay-container button')].find(
      (b) => b.textContent?.trim() === label,
    );
    if (!found) {
      throw new Error(`no dialog button "${label}"`);
    }
    return found as HTMLButtonElement;
  }

  function nameInput(index: number): HTMLInputElement {
    return el.querySelectorAll<HTMLInputElement>('input[data-part-name]')[index];
  }

  async function typePartName(index: number, value: string, commit: 'enter' | 'blur') {
    const input = nameInput(index);
    input.value = value;
    input.dispatchEvent(new Event('input'));
    if (commit === 'enter') {
      input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }));
    } else {
      input.dispatchEvent(new Event('blur'));
    }
    await settle();
  }

  it('REQ-SI-010: the file input accepts STEP and IGES extensions', async () => {
    await open();
    expect(fileInput().accept).toBe('.stp,.step,.igs,.iges');
    expect(el.textContent).toContain('STEP');
    expect(el.textContent).toContain('IGES');
  });

  it('REQ-SI-014: choosing a file uploads it and shows that it is being processed', async () => {
    await open();
    const file = await choose();
    const request = await sent(`${URL}/geometry`);
    expect((request.request.body as FormData).get('file')).toBe(file);
    request.flush(processingSetup());
    await settle();
    expect(el.querySelector('mat-progress-bar')).not.toBeNull();
    expect(el.textContent).toContain('seal.step');
    expect(el.textContent).toContain('being processed');
    expect(fileInput().disabled).toBe(true);
  });

  it.each([
    [415, 'Parasolid files (.x_t) are not supported. Use STEP or IGES.'],
    [413, 'The file is larger than the limit of 50 MB.'],
    [409, 'The previous upload is still being processed.'],
  ])('REQ-SI-011 to 013: a %i reason is shown in the upload zone', async (status, detail) => {
    await open();
    await choose('model.x_t');
    (await sent(`${URL}/geometry`)).flush({ status, detail }, { status, statusText: 'Refused' });
    await settle();
    expect(el.querySelector('.upload [role="alert"]')?.textContent).toContain(detail);
    expect(fileInput().disabled).toBe(false);
  });

  it('REQ-SI-013: a file above the limit is not sent; the message states the limit', async () => {
    await open(readySetup()); // with a geometry: no replacement question for a file that cannot be sent
    const file = new File(['x'], 'huge.step');
    Object.defineProperty(file, 'size', { value: 50 * 1024 * 1024 + 1 });
    Object.defineProperty(fileInput(), 'files', { value: [file], configurable: true });
    fileInput().dispatchEvent(new Event('change'));
    await settle();
    http.expectNone(() => true);
    expect(document.querySelector('mat-dialog-container')).toBeNull();
    expect(el.querySelector('.upload [role="alert"]')?.textContent).toContain(
      'The file is larger than the limit of 50 MB.',
    );
  });

  it('REQ-SI-013: a file of exactly the limit is sent', async () => {
    await open();
    const file = new File(['x'], 'limit.step');
    Object.defineProperty(file, 'size', { value: 50 * 1024 * 1024 });
    Object.defineProperty(fileInput(), 'files', { value: [file], configurable: true });
    fileInput().dispatchEvent(new Event('change'));
    await settle();
    (await sent(`${URL}/geometry`)).flush(processingSetup());
  });

  it('REQ-SI-016: a failed import shows the reason and offers to upload again', async () => {
    await open(
      emptySetup({ geometry_import: pendingImport('failed', 'The file contains no solid parts.') }),
    );
    expect(el.querySelector('.upload [role="alert"]')?.textContent).toContain(
      'The file contains no solid parts.',
    );
    const again = [...el.querySelectorAll('button')].find(
      (b) => b.textContent?.trim() === 'Upload again',
    );
    expect(again).toBeTruthy();
    expect(fileInput().disabled).toBe(false);
  });

  function button(label: string): HTMLButtonElement | undefined {
    return [...el.querySelectorAll('button')].find((b) => b.textContent?.trim() === label);
  }

  const REASON = 'The file contains surfaces that do not form a closed part.';

  it('REQ-SI-104: with a previous geometry, a failed upload is a neutral note, not an alert', async () => {
    await open(readySetup({ geometry_import: pendingImport('failed', REASON) }));
    const note = el.querySelector('.failed-upload.note');
    expect(note?.getAttribute('role')).toBe('status');
    expect(note?.textContent).toContain('seal.step');
    expect(note?.textContent).toContain(REASON);
    expect(note?.textContent).toContain('previous geometry is still in use');
    expect(el.querySelector('.upload [role="alert"]')?.textContent?.trim()).toBe('');
    expect(button('Dismiss')).toBeTruthy();
  });

  it('REQ-SI-104: without a previous geometry, a failed upload stays an alert and can be dismissed', async () => {
    await open(emptySetup({ geometry_import: pendingImport('failed', REASON) }));
    expect(el.querySelector('.failed-upload.note')).toBeNull();
    expect(el.querySelector('.upload [role="alert"]')?.textContent).toContain(REASON);
    expect(button('Dismiss')).toBeTruthy();
  });

  it('REQ-SI-105: "Dismiss" removes the failed upload, and the message is gone', async () => {
    await open(readySetup({ geometry_import: pendingImport('failed', REASON) }));
    button('Dismiss')?.click();
    const request = await sent(`${URL}/geometry-import`);
    expect(request.request.method).toBe('DELETE');
    request.flush(readySetup());
    await settle();
    expect(el.querySelector('.failed-upload')).toBeNull();
    expect(el.textContent).not.toContain(REASON);
    expect(button('Dismiss')).toBeUndefined();
    expect(button('Replace file')).toBeTruthy();
  });

  it('REQ-SI-106: a refused dismissal shows the reason and keeps the message', async () => {
    await open(readySetup({ geometry_import: pendingImport('failed', REASON) }));
    button('Dismiss')?.click();
    const detail = 'The uploaded file of this setup is still being processed.';
    (await sent(`${URL}/geometry-import`)).flush(
      { title: 'Conflict', status: 409, detail },
      { status: 409, statusText: 'Conflict' },
    );
    await settle();
    expect(el.querySelector('.upload [role="alert"]')?.textContent).toContain(detail);
    expect(el.querySelector('.failed-upload.note')?.textContent).toContain(REASON);
  });

  it('shows no dismiss action without a failed upload', async () => {
    await open(readySetup());
    expect(el.querySelector('.failed-upload')).toBeNull();
    expect(button('Dismiss')).toBeUndefined();
  });

  it('shows the file of the current geometry', async () => {
    await open(readySetup());
    const info = el.querySelector('.file-info')?.textContent ?? '';
    expect(info).toContain('seal.step');
    expect(info).toContain('STEP');
    expect(el.querySelector('.file-info time')?.getAttribute('datetime')).toBe(
      '2026-12-03T10:05:00Z',
    );
  });

  it('REQ-SI-018: replacing a geometry asks first and sends replace=true only after confirming', async () => {
    await open(readySetup());
    await choose('new.step');
    http.expectNone(`${URL}/geometry`);
    expect(document.querySelector('.cdk-overlay-container')?.textContent).toContain(
      'everything entered for its parts',
    );
    overlayButton('Cancel').click();
    await settle();
    http.expectNone(`${URL}/geometry?replace=true`);

    await choose('new.step');
    overlayButton('Replace').click();
    await settle();
    (await sent(`${URL}/geometry?replace=true`)).flush(
      readySetup({ geometry_import: pendingImport('processing') }),
    );
    await settle();
    expect(el.textContent).toContain('being processed');
  });

  it('REQ-SI-022: a part is renamed on Enter and on blur; an unchanged name is not sent', async () => {
    await open(readySetup());
    expect(nameInput(0).value).toBe('Assembly');
    expect(nameInput(0).getAttribute('aria-label')).toBe('Name of part Assembly');

    await typePartName(2, 'O-Ring', 'enter');
    (await sent(`${URL}/parts/${PARTS[2].part_id}`)).flush({ ...PARTS[2], name: 'O-Ring' });
    // The setup is read again: the readiness report names the parts (REQ-SI-086).
    const renamed = [PARTS[0], PARTS[1], { ...PARTS[2], name: 'O-Ring' }];
    (await sent(URL)).flush(readySetup({ parts: renamed }));
    await settle();
    expect(nameInput(2).value).toBe('O-Ring');

    await typePartName(0, ' Housing ', 'blur');
    const request = await sent(`${URL}/parts/${PARTS[0].part_id}`);
    expect(request.request.body).toEqual({ name: 'Housing' });
    request.flush({ ...PARTS[0], name: 'Housing' });
    (await sent(URL)).flush(
      readySetup({ parts: [{ ...PARTS[0], name: 'Housing' }, renamed[1], renamed[2]] }),
    );
    await settle();

    await typePartName(1, 'Assembly.2', 'blur');
    http.expectNone(`${URL}/parts/${PARTS[1].part_id}`);
  });

  it('REQ-SI-107: the upload area stays as it is while a part name is being stored', async () => {
    await open(readySetup());
    const area = el.querySelector('.upload') as HTMLElement;
    const before = area.textContent;
    await typePartName(2, 'O-Ring', 'enter');
    const request = await sent(`${URL}/parts/${PARTS[2].part_id}`);
    expect(store.saving()).toBe(true);
    expect(area.textContent).toBe(before);
    expect(area.querySelector('mat-progress-bar')).toBeNull();
    expect(fileInput().disabled).toBe(false);

    request.flush({ ...PARTS[2], name: 'O-Ring' });
    (await sent(URL)).flush(readySetup());
    await settle();
  });

  it('REQ-SI-107: the upload area shows that a file is being sent', async () => {
    await open();
    await choose();
    const request = await sent(`${URL}/geometry`);
    expect(el.querySelector('.upload')?.textContent).toContain('Sending the file');
    expect(fileInput().disabled).toBe(true);
    request.flush(processingSetup());
    await settle();
    expect(store.uploading()).toBe(false);
  });

  it('REQ-SI-023: the server reason of a refused name is shown at the field', async () => {
    await open(readySetup());
    await typePartName(1, 'Assembly', 'enter');
    (await sent(`${URL}/parts/${PARTS[1].part_id}`)).flush(
      { status: 422, errors: [{ field: 'body.name', message: 'Another part has this name.' }] },
      { status: 422, statusText: 'Unprocessable Content' },
    );
    await settle();
    const row = nameInput(1).closest('li') as HTMLElement;
    expect(row.querySelector('[role="alert"]')?.textContent).toContain(
      'Another part has this name.',
    );
    expect(nameInput(1).getAttribute('aria-invalid')).toBe('true');
    expect(nameInput(1).value).toBe('Assembly'); // the user's text stays for correction
  });

  it('REQ-SI-025: focusing a name field selects that part', async () => {
    await open(readySetup());
    nameInput(1).dispatchEvent(new Event('focus'));
    expect(store.selectedPartId()).toBe(PARTS[1].part_id);
  });
});
