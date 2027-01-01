import { ChangeDetectionStrategy, Component } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { HttpErrorResponse } from '@angular/common/http';
import { MATERIAL_ANIMATIONS } from '@angular/material/core';
import { MatDialog } from '@angular/material/dialog';
import { FormErrors, SAVE_FAILED_MESSAGE, toFormErrors } from '../../../core/api/problem';
import { STALE_PROBLEM } from '../testing/setup-fixtures';
import { NameDialog, NameDialogData } from './name-dialog';

const FAILED: FormErrors = { fieldErrors: {}, formError: SAVE_FAILED_MESSAGE };
const STALE = toFormErrors(new HttpErrorResponse({ status: 412, error: STALE_PROBLEM }));

@Component({ template: '', changeDetection: ChangeDetectionStrategy.OnPush })
class Opener {}

// What the setup list sends and shows is tested in setup-list.spec.ts.
describe('NameDialog', () => {
  let fixture: ComponentFixture<Opener>;
  let save: ReturnType<typeof vi.fn<NameDialogData['save']>>;
  let reload: ReturnType<typeof vi.fn<() => void>>;
  let closed: ReturnType<typeof vi.fn<(saved: boolean | undefined) => void>>;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [{ provide: MATERIAL_ANIMATIONS, useValue: { animationsDisabled: true } }],
    });
    fixture = TestBed.createComponent(Opener);
    save = vi.fn<NameDialogData['save']>().mockResolvedValue(null);
    reload = vi.fn<() => void>();
    closed = vi.fn<(saved: boolean | undefined) => void>();
  });

  afterEach(() => {
    // A dialog a test left open must not reach the next test.
    document.querySelector('.cdk-overlay-container')?.replaceChildren();
  });

  async function settle() {
    await new Promise((resolve) => setTimeout(resolve));
    await fixture.whenStable();
    fixture.detectChanges();
  }

  async function open(initialName = 'O-ring seal') {
    const data = { title: 'Rename setup', action: 'Rename', initialName, save, reload };
    TestBed.inject(MatDialog)
      .open<NameDialog, NameDialogData, boolean>(NameDialog, { data })
      .afterClosed()
      .subscribe(closed);
    await settle();
  }

  function dialog(): HTMLElement {
    return document.querySelector<HTMLElement>('mat-dialog-container')!;
  }

  function text(node: Element | null | undefined): string {
    return (node?.textContent ?? '').replace(/\s+/g, ' ').trim();
  }

  function button(name: string): HTMLButtonElement {
    return [...dialog().querySelectorAll('button')].find((b) => text(b) === name)!;
  }

  async function click(name: string) {
    button(name).click();
    await settle();
  }

  /** Enter in the field submits the form. */
  async function pressEnter() {
    dialog()
      .querySelector('form')!
      .dispatchEvent(new Event('submit', { cancelable: true }));
    await settle();
  }

  const input = () => dialog().querySelector('input')!;

  async function type(value: string) {
    input().value = value;
    input().dispatchEvent(new Event('input'));
    await settle();
  }

  function described(): string {
    return text(document.getElementById(input().getAttribute('aria-describedby') ?? ''));
  }

  const message = () => text(dialog().querySelector('p[role="alert"]'));

  it('REQ-SI-003: a name of spaces only is refused at the field and not saved', async () => {
    await open();
    await type('   ');
    await pressEnter();
    expect(described()).toBe('Enter a name.');
    expect(input().getAttribute('aria-invalid')).toBe('true');
    expect(save).not.toHaveBeenCalled();
    expect(closed).not.toHaveBeenCalled();
  });

  it('REQ-SI-003: a refused name is explained until it is changed, and can then be saved', async () => {
    const reason = 'This name cannot be used.';
    save.mockResolvedValueOnce({ fieldErrors: { name: reason }, formError: null });
    await open();
    await type('Seal v2');
    await click('Rename');
    expect(described()).toBe(reason);
    expect(closed).not.toHaveBeenCalled();

    await type('Seal v3');
    expect(dialog().querySelector('mat-error')).toBeNull();
    await click('Rename');
    expect(save.mock.calls).toEqual([['Seal v2'], ['Seal v3']]);
    expect(closed).toHaveBeenCalledExactlyOnceWith(true);
  });

  it('REQ-GR-083: while a name is being saved it is not sent again', async () => {
    let answer: (errors: FormErrors | null) => void = () => undefined;
    save.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
    await open();
    await type('Seal final');
    await click('Rename');
    expect(button('Rename').disabled).toBe(true);
    await pressEnter();
    expect(save).toHaveBeenCalledTimes(1);
    expect(closed).not.toHaveBeenCalled();

    answer(null);
    await settle();
    expect(closed).toHaveBeenCalledExactlyOnceWith(true);
  });

  it('REQ-SI-002: after a failure the typed name stays and can be saved again', async () => {
    save.mockResolvedValueOnce(FAILED);
    await open();
    await type('Seal final');
    await click('Rename');
    expect(message()).toBe('Could not save. Try again.');
    expect(input().value).toBe('Seal final');
    expect(button('Rename').disabled).toBe(false);

    let answer: (errors: FormErrors | null) => void = () => undefined;
    save.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
    await click('Rename');
    // The old reason is not shown while the next try runs.
    expect(message()).toBe('');
    answer(null);
    await settle();
    expect(save).toHaveBeenLastCalledWith('Seal final');
    expect(closed).toHaveBeenCalledExactlyOnceWith(true);
  });

  it('REQ-GR-075: after a refusal for the version the name is not saved on its own', async () => {
    save.mockResolvedValueOnce(STALE);
    await open();
    await type('Seal final');
    await click('Rename');
    expect(text(dialog().querySelector('app-stale-version-banner'))).toContain(
      'Bert Example changed this setup',
    );
    // The banner says it; there is no second message.
    expect(message()).toBe('');

    await click('Cancel');
    expect(save).toHaveBeenCalledTimes(1);
    expect(dialog()).toBeNull();
    expect(closed.mock.calls[0][0]).toBeFalsy();
  });

  it('REQ-SI-002: "Cancel" saves nothing', async () => {
    await open();
    await type('Seal final');
    await click('Cancel');
    expect(dialog()).toBeNull();
    expect(save).not.toHaveBeenCalled();
    expect(closed.mock.calls[0][0]).toBeFalsy();
  });

  it('REQ-SI-095: the dialog and its field have names', async () => {
    await open();
    const title = document.getElementById(dialog().getAttribute('aria-labelledby') ?? '');
    expect(text(title)).toBe('Rename setup');
    expect(text(input().labels?.[0])).toBe('Name');
  });
});
