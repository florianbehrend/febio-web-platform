/** What the screens need to know about an item that has an owner (spec 006). */
export interface OwnedItem {
  /** The user owns the item, or is in a group it is shared with (REQ-GR-060). */
  readonly may_change: boolean;
  readonly owner_display_name: string | null;
}

/**
 * The items a list shows (REQ-OW-035, REQ-GR-070). With the switch off: the user's own items,
 * the items shared with a group of the user, and the items without an owner, which are shared and read-only like predefined materials. With the
 * switch on: every item. The order is kept.
 */
export function visibleItems<T extends OwnedItem>(items: readonly T[], showEveryone: boolean): T[] {
  return showEveryone
    ? [...items]
    : items.filter((item) => item.may_change || item.owner_display_name === null);
}
