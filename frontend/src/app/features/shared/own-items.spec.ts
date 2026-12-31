import { visibleItems } from './own-items';

const MINE = { name: 'mine', may_change: true, owner_display_name: 'Anna Example' };
const THEIRS = { name: 'theirs', may_change: false, owner_display_name: 'Bert Example' };
const UNOWNED = { name: 'unowned', may_change: false, owner_display_name: null };

describe('visibleItems', () => {
  it("REQ-OW-035: off shows the user's own items and the items without an owner", () => {
    expect(visibleItems([MINE, THEIRS, UNOWNED], false)).toEqual([MINE, UNOWNED]);
  });

  it('REQ-GR-070: off also shows the items shared with a group of the user', () => {
    const shared = { ...THEIRS, name: 'shared', may_change: true, owned_by_me: false };
    expect(visibleItems([MINE, THEIRS, shared], false)).toEqual([MINE, shared]);
  });

  it('REQ-OW-035: on shows every item, in the given order', () => {
    expect(visibleItems([THEIRS, MINE, UNOWNED], true)).toEqual([THEIRS, MINE, UNOWNED]);
  });

  it('REQ-OW-035: predefined materials (no owner) stay visible when off', () => {
    const predefined = { ...UNOWNED, name: 'Steel', predefined: true };
    expect(visibleItems([predefined, THEIRS], false)).toEqual([predefined]);
  });
});
