import type { ApiSchemas } from '../../../core/api/api-client';
import { O_RING_TEAM } from '../../setups/testing/setup-fixtures';

type Member = ApiSchemas['GroupMember'];
type Group = ApiSchemas['GroupDetail'];
type Summary = ApiSchemas['GroupSummary'];

export function member(name: string, change: Partial<Member> = {}): Member {
  return {
    account_id: `3f0c1b0e-0000-4000-8000-${name.toLowerCase().padEnd(12, '0')}`,
    display_name: `${name} Example`,
    me: false,
    manager: false,
    active: true,
    ...change,
  };
}

export const ANNA = member('Anna', { manager: true });
export const BERT = member('Bert');
/** A deactivated account stays a member (REQ-GR-012). */
export const EMIL = member('Emil', { active: false });

/** The O-ring team as Anna, its manager, sees it. */
export function asManager(change: Partial<Group> = {}): Group {
  return {
    ...O_RING_TEAM,
    member_count: 3,
    i_am_member: true,
    i_am_manager: true,
    members: [{ ...ANNA, me: true }, BERT, EMIL],
    ...change,
  };
}

/** The O-ring team as Bert, a member, sees it. */
export function asMember(): Group {
  return asManager({ i_am_manager: false, members: [ANNA, { ...BERT, me: true }, EMIL] });
}

/** The O-ring team as someone who is not in it sees it. */
export function asOutsider(): Group {
  return asManager({ i_am_member: false, i_am_manager: false, members: [ANNA, BERT, EMIL] });
}

export function groupSummary(
  id: string,
  name: string,
  count: number,
  change: Partial<Summary> = {},
): Summary {
  return { id, name, member_count: count, i_am_member: false, i_am_manager: false, ...change };
}
