import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

/**
 * Who owns a setup or material (REQ-OW-013, REQ-OW-030): the owner's display name, or "no
 * owner". A predefined material shows nothing here; it keeps its own "predefined" label. A shared
 * item also names the groups it is shared with (REQ-GR-071).
 */
@Component({
  selector: 'app-owner-label',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @if (!predefined()) {
      <span class="label" [class.none]="ownerDisplayName() === null">{{
        ownerDisplayName() ?? 'no owner'
      }}</span>
    }
    @if (groups()) {
      <span class="shared">Shared with: {{ groups() }}</span>
    }
  `,
  styleUrl: './owner-label.scss',
})
export class OwnerLabel {
  readonly ownerDisplayName = input.required<string | null>();
  readonly predefined = input(false);
  readonly sharedWith = input<readonly { name: string }[]>([]);
  protected readonly groups = computed(() =>
    this.sharedWith()
      .map((group) => group.name)
      .join(', '),
  );
}
