import { ChangeDetectionStrategy, Component, signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { MATERIAL_ANIMATIONS } from '@angular/material/core';
import { MatSelectModule } from '@angular/material/select';
import { CommitTypeahead } from './commit-typeahead';

@Component({
  imports: [MatSelectModule, CommitTypeahead],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <mat-select
      appCommitTypeahead
      aria-label="Material"
      [value]="value()"
      (selectionChange)="value.set($event.value)"
      [typeaheadDebounceInterval]="interval"
    >
      <mat-option value="rubber">Rubber 50 Shore A</mat-option>
      <mat-option value="stainless" disabled>Stainless steel</mat-option>
      <mat-option value="steel">Steel</mat-option>
      <mat-option value="nbr">NBR 70</mat-option>
      <mat-option value="steel-2">Steel 2</mat-option>
    </mat-select>
  `,
})
class Host {
  readonly value = signal<string | null>(null);
  readonly interval = 50;
}

describe('CommitTypeahead', () => {
  async function render() {
    TestBed.configureTestingModule({
      imports: [Host],
      providers: [{ provide: MATERIAL_ANIMATIONS, useValue: { animationsDisabled: true } }],
    });
    const fixture = TestBed.createComponent(Host);
    await fixture.whenStable();
    const select = fixture.nativeElement.querySelector('mat-select') as HTMLElement;
    select.focus();
    return { fixture, select, host: fixture.componentInstance };
  }

  function type(select: HTMLElement, text: string) {
    for (const key of text) {
      select.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true }));
    }
  }

  function leave(select: HTMLElement) {
    select.dispatchEvent(new FocusEvent('focusout', { bubbles: true }));
    select.blur();
  }

  it('REQ-SI-095: letters typed just before leaving a closed select pick the entry', async () => {
    const { select, host } = await render();
    type(select, 'St');
    leave(select);
    expect(host.value()).toBe('steel'); // "Stainless steel" is disabled and skipped
  });

  it('REQ-SI-095: the search starts after the selected entry, as Material does', async () => {
    const { fixture, select, host } = await render();
    host.value.set('steel');
    await fixture.whenStable();
    type(select, 'St');
    leave(select);
    expect(host.value()).toBe('steel-2');
  });

  it('REQ-SI-095: letters that match nothing leave the select unchanged', async () => {
    const { select, host } = await render();
    type(select, 'X');
    leave(select);
    expect(host.value()).toBeNull();
  });

  it('REQ-SI-095: after the pause, Material picks the entry and leaving changes nothing', async () => {
    const { fixture, select, host } = await render();
    type(select, 'St');
    await new Promise((resolve) => setTimeout(resolve, 120));
    await fixture.whenStable();
    expect(host.value()).toBe('steel');
    leave(select);
    expect(host.value()).toBe('steel');
  });

  it('leaving without typing changes nothing', async () => {
    const { select, host } = await render();
    leave(select);
    expect(host.value()).toBeNull();
  });
});
