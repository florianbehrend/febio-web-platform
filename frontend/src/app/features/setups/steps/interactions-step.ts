import {
  ChangeDetectionStrategy,
  Component,
  computed,
  effect,
  inject,
  signal,
  untracked,
} from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { FormErrors } from '../../../core/api/problem';
import { Contact, Part, SetupStore } from '../setup.store';
import { parseNumber } from './vector-input';

const FRICTION_MESSAGE = 'Enter a number of 0 or more.';
const HIGH_FRICTION_NOTE =
  'A coefficient of friction above 1 is unusually high. It is saved as entered.';

interface Row {
  contact: Contact;
  /** The two parts in the order of the part list. */
  first: Part | undefined;
  second: Part | undefined;
  names: [string, string];
}

/**
 * Step 4 of a setup: which parts touch and how much they rub (contracts/ui-screens.md;
 * REQ-SI-060 to REQ-SI-064). A pair of parts has one contact, so the form offers only
 * pairs that are still free.
 */
@Component({
  selector: 'app-interactions-step',
  imports: [MatButtonModule, MatFormFieldModule, MatIconModule, MatInputModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './interactions-step.html',
  styleUrl: './interactions-step.scss',
})
export class InteractionsStep {
  protected readonly store = inject(SetupStore);

  protected readonly adding = signal(false);
  protected readonly partA = signal('');
  protected readonly partB = signal('');
  protected readonly friction = signal('');
  protected readonly formErrors = signal<Record<string, string>>({});
  /** Why the last change of a contact was refused, by contact ID. */
  protected readonly rowErrors = signal<Record<string, string>>({});
  protected readonly highNote = HIGH_FRICTION_NOTE;

  /** Friction fields left while another save was running, by contact ID (REQ-SI-094). */
  private readonly waiting = new Map<string, HTMLInputElement>();

  constructor() {
    effect(() => {
      if (!this.store.saving()) {
        untracked(() => this.saveWaiting());
      }
    });
  }

  /** Save what was left during a save: row by row, until one of them starts a save. */
  private saveWaiting(): void {
    for (const [contactId, input] of [...this.waiting]) {
      if (this.store.saving()) {
        return; // the rest follows when this save has ended
      }
      this.waiting.delete(contactId);
      const contact = this.store.contacts().find((c) => c.contact_id === contactId);
      if (contact) {
        void this.saveFriction(contact, input);
      }
    }
  }

  protected readonly rows = computed<Row[]>(() => {
    const parts = this.store.parts();
    const position = (id: string) => parts.findIndex((p) => p.part_id === id);
    return this.store.contacts().map((contact) => {
      const [a, b] = [contact.part_a_id, contact.part_b_id].sort(
        (x, y) => position(x) - position(y),
      );
      const first = parts.find((p) => p.part_id === a);
      const second = parts.find((p) => p.part_id === b);
      return { contact, first, second, names: [first?.name ?? '?', second?.name ?? '?'] };
    });
  });

  /** Parts that can still get a contact with the given part. */
  private free(partId: string): Part[] {
    const taken = new Set(
      this.store
        .contacts()
        .filter((c) => c.part_a_id === partId || c.part_b_id === partId)
        .map((c) => (c.part_a_id === partId ? c.part_b_id : c.part_a_id)),
    );
    return this.store.parts().filter((p) => p.part_id !== partId && !taken.has(p.part_id));
  }

  protected readonly firstOptions = computed(() =>
    this.store.parts().filter((p) => this.free(p.part_id).length > 0),
  );
  protected readonly secondOptions = computed(() => (this.partA() ? this.free(this.partA()) : []));
  protected readonly tooFewParts = computed(() => this.store.parts().length < 2);
  protected readonly canAdd = computed(() => this.firstOptions().length > 0);
  protected readonly frictionIsHigh = computed(() => parseNumber(this.friction()) > 1);

  protected start(): void {
    this.partA.set('');
    this.partB.set('');
    this.friction.set('');
    this.formErrors.set({});
    this.adding.set(true);
  }

  protected cancel(): void {
    this.adding.set(false);
  }

  protected chooseA(event: Event): void {
    this.partA.set((event.target as HTMLSelectElement).value);
    if (!this.secondOptions().some((p) => p.part_id === this.partB())) {
      this.partB.set('');
    }
    if (this.partA()) {
      this.store.select(this.partA());
    }
  }

  protected chooseB(event: Event): void {
    this.partB.set((event.target as HTMLSelectElement).value);
  }

  protected typeFriction(event: Event): void {
    this.friction.set((event.target as HTMLInputElement).value);
  }

  protected async add(event: Event): Promise<void> {
    event.preventDefault();
    const value = parseNumber(this.friction());
    const errors: Record<string, string> = {};
    if (!this.partA() || !this.partB()) {
      errors['form'] = 'Choose two parts.';
    }
    if (Number.isNaN(value) || value < 0) {
      errors['friction_coefficient'] = FRICTION_MESSAGE;
    }
    this.formErrors.set(errors);
    if (Object.keys(errors).length > 0 || this.store.saving()) {
      return;
    }
    const refused = await this.store.createContact({
      part_a_id: this.partA(),
      part_b_id: this.partB(),
      friction_coefficient: value,
    });
    if (refused) {
      const { friction_coefficient: friction, ...others } = refused.fieldErrors;
      const form = [refused.formError, ...Object.values(others)].filter(Boolean).join(' ');
      this.formErrors.set({
        ...(friction ? { friction_coefficient: friction } : {}),
        ...(form ? { form } : {}),
      });
    } else {
      this.adding.set(false);
    }
  }

  /** Save the friction of a row when it was changed (on blur or Enter). */
  protected async saveFriction(contact: Contact, input: HTMLInputElement): Promise<void> {
    const value = parseNumber(input.value);
    if (Number.isNaN(value) || value < 0) {
      this.setRowError(contact.contact_id, FRICTION_MESSAGE);
      return;
    }
    this.setRowError(contact.contact_id, '');
    if (value === contact.friction_coefficient) {
      this.waiting.delete(contact.contact_id);
      return;
    }
    if (this.store.saving()) {
      // Not dropped: saved as soon as the running save has ended.
      this.waiting.set(contact.contact_id, input);
      return;
    }
    this.showRow(contact, await this.store.updateContact(contact.contact_id, value));
  }

  protected async remove(contact: Contact): Promise<void> {
    this.showRow(contact, await this.store.deleteContact(contact.contact_id));
  }

  private showRow(contact: Contact, errors: FormErrors | null): void {
    this.setRowError(
      contact.contact_id,
      errors
        ? [errors.formError, ...Object.values(errors.fieldErrors)].filter(Boolean).join(' ')
        : '',
    );
  }

  private setRowError(contactId: string, message: string): void {
    this.rowErrors.update((all) => {
      const next = { ...all };
      if (message) {
        next[contactId] = message;
      } else {
        delete next[contactId];
      }
      return next;
    });
  }
}
