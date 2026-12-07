import { Directive, OnDestroy, inject } from '@angular/core';
import { MatOption } from '@angular/material/core';
import { MatSelect } from '@angular/material/select';

/** The pause after which Material's typeahead picks an entry, if the select sets none (CDK). */
const DEFAULT_TYPEAHEAD_MS = 200;

/**
 * Letters typed into a closed `mat-select` pick an entry when the user leaves it, even before
 * Material's typeahead pause has run out (REQ-SI-095).
 *
 * A closed Material select picks the entry for typed letters only after a short pause, and it
 * drops letters still waiting when it loses focus. Typing "St" and pressing Tab at once would
 * leave the select unchanged, while a native `<select>` picked "Steel". This directive keeps
 * its own copy of the letters and picks the same entry on focus loss, as a user would do.
 *
 * Use it on every single-choice `mat-select`: `<mat-select appCommitTypeahead …>`.
 */
@Directive({
  selector: 'mat-select[appCommitTypeahead]',
  host: {
    '(keydown)': 'track($event)',
    '(focusout)': 'commit()',
    '(openedChange)': 'clear()',
  },
})
export class CommitTypeahead implements OnDestroy {
  private readonly select = inject(MatSelect);
  private letters = '';
  /** The entry selected when the letters started; the search starts after it, as Material's. */
  private startIndex = -1;
  private timer: ReturnType<typeof setTimeout> | undefined;

  protected track(event: KeyboardEvent): void {
    if (this.select.panelOpen || this.select.disabled || this.select.multiple) {
      return;
    }
    const letter = event.key.length === 1 && !event.ctrlKey && !event.metaKey && !event.altKey;
    // Space opens the select, unless the user is already typing (then it is part of the text).
    if (!letter || (event.key === ' ' && this.letters === '')) {
      return;
    }
    if (this.letters === '') {
      this.startIndex = this.options().findIndex((option) => option.selected);
    }
    this.letters += event.key.toLocaleUpperCase();
    clearTimeout(this.timer);
    // Once the pause has run out, Material has picked the entry itself.
    this.timer = setTimeout(
      () => this.clear(),
      this.select.typeaheadDebounceInterval ?? DEFAULT_TYPEAHEAD_MS,
    );
  }

  protected commit(): void {
    if (this.letters === '') {
      return;
    }
    const letters = this.letters;
    this.clear();
    const options = this.options();
    for (let step = 1; step <= options.length; step++) {
      const option = options[(this.startIndex + step) % options.length];
      if (!option.disabled && option.viewValue.toLocaleUpperCase().trim().startsWith(letters)) {
        // The same path as a click or Material's own typeahead: the value, the form control
        // and `selectionChange` all follow.
        option._selectViaInteraction();
        return;
      }
    }
  }

  protected clear(): void {
    this.letters = '';
    clearTimeout(this.timer);
  }

  ngOnDestroy(): void {
    clearTimeout(this.timer);
  }

  private options(): MatOption[] {
    return this.select.options?.toArray() ?? [];
  }
}
