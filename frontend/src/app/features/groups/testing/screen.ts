import { vi } from 'vitest';
import type { HttpTestingController } from '@angular/common/http/testing';

/** Small helpers for the unit tests of the group screens and the dialogs they open. */

export function overlay(): HTMLElement {
  return document.querySelector('.cdk-overlay-container') as HTMLElement;
}

/** Text with runs of whitespace as one space. */
export function text(node: Element | null | undefined): string {
  return (node?.textContent ?? '').replace(/\s+/g, ' ').trim();
}

/** The names of the buttons in `root`: the aria-label, or the text without icons. */
export function buttonNames(root: ParentNode): string[] {
  return [...root.querySelectorAll('button')].map((button) => {
    const copy = button.cloneNode(true) as HTMLElement;
    copy.querySelectorAll('mat-icon').forEach((icon) => icon.remove());
    return button.getAttribute('aria-label') ?? text(copy);
  });
}

export function button(root: ParentNode, name: string): HTMLButtonElement {
  const found = root.querySelectorAll('button')[buttonNames(root).indexOf(name)];
  if (!found) {
    throw new Error(`no button "${name}" in ${buttonNames(root).join(', ')}`);
  }
  return found;
}

/** The labels of the checkboxes in `root`, those that are checked marked with a star. */
export function choices(root: ParentNode): string[] {
  return [...root.querySelectorAll('mat-checkbox')].map(
    (box) => (box.querySelector('input')?.checked ? '*' : '') + text(box.querySelector('label')),
  );
}

export function choose(root: ParentNode, label: string): void {
  const found = [...root.querySelectorAll('mat-checkbox')].find(
    (box) => text(box.querySelector('label')) === label,
  );
  if (!found) {
    throw new Error(`no choice "${label}"`);
  }
  found.querySelector('input')?.click();
}

export function type(root: ParentNode, value: string): void {
  const input = root.querySelector<HTMLInputElement>('input:not([type="checkbox"])');
  if (!input) {
    throw new Error('no text field');
  }
  input.value = value;
  input.dispatchEvent(new Event('input'));
}

/** The request to `url`, once it has been sent. */
export function sent(http: HttpTestingController, url: string) {
  return vi.waitFor(() => http.expectOne(url));
}

export const NO_CONTENT = { status: 204, statusText: 'No Content' };

/** The body and options that answer a request with a Problem. */
export function refused(status: number, detail: string) {
  return [
    { type: 'about:blank', title: 'Refused', status, detail },
    { status, statusText: 'Refused' },
  ] as const;
}
