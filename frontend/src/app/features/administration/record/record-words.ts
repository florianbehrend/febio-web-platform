/**
 * The codes of the administration record in words (contracts/ui-screens.md, "Record"). The
 * codes of the later pull requests of spec 013 are here already, so an entry never shows a
 * raw code; a code this version does not know is shown as it is.
 */
const ACTIONS: Readonly<Record<string, string>> = {
  account_created: 'Created an account',
  temporary_password_set: 'Set a temporary password',
  password_set_by_command: 'Set a password',
  account_deactivated: 'Deactivated an account',
  account_reactivated: 'Reactivated an account',
  administrator_granted: 'Gave the administrator role',
  administrator_revoked: 'Took the administrator role back',
  ownership_transferred: 'Transferred ownership',
  group_manager_named: 'Named a group manager',
  group_deleted: 'Deleted a group',
  item_shared: 'Shared an item with a group',
  item_unshared: 'Stopped sharing an item with a group',
};

/** Each continues the sentence "Refused: …". */
const REASONS: Readonly<Record<string, string>> = {
  last_administrator: 'the platform needs at least one active administrator',
  own_account: 'it was the administrator’s own account',
  not_found: 'not found',
  target_deactivated: 'the account is deactivated',
  duplicate_sign_in_name: 'the sign-in name is already in use',
  password_rule: 'the password did not meet the rules',
  predefined_material: 'a predefined material has no owner',
  has_active_manager: 'the group has an active manager',
  not_a_member: 'the account is not a member of the group',
  owner_active: 'the owner is active',
  own_group: 'the administrator is a member of the group',
  not_shareable: 'the item cannot be shared',
};

export const SERVER_COMMAND = 'Server command';

function words(table: Readonly<Record<string, string>>, code: string): string {
  return Object.hasOwn(table, code) ? table[code] : code;
}

export function actionInWords(action: string): string {
  return words(ACTIONS, action);
}

/** "Done", or "Refused: <reason in words>". */
export function outcomeInWords(outcome: string, reason: string | null): string {
  if (outcome === 'done') {
    return 'Done';
  }
  return reason ? `Refused: ${words(REASONS, reason)}` : 'Refused';
}

/** Who did it: the administrator's name at the time, or the server command (REQ-AD-065). */
export function actorInWords(actorKind: string, actorName: string | null): string {
  return actorKind === 'server_command' ? SERVER_COMMAND : (actorName ?? 'Administrator');
}

/** What an entry needs to say what it applied to. */
interface Target {
  action: string;
  target_kind: string;
  target_name: string | null;
  details: Readonly<Record<string, unknown>>;
}

/**
 * What the action applied to. A transfer names what went to whom: "Items of Anna Example →
 * Bert Example", "Items without an owner → Bert Example", "O-ring seal → Bert Example"
 * (REQ-AD-030); a refused one may name no new owner.
 */
export function targetInWords(entry: Target): string {
  if (entry.action !== 'ownership_transferred') {
    return entry.target_name ?? '–';
  }
  const { source, to_name: to } = entry.details;
  let what: string;
  if (entry.target_kind === 'items') {
    what =
      entry.target_name !== null
        ? `Items of ${entry.target_name}`
        : source === 'account'
          ? 'Items of an account'
          : 'Items without an owner';
  } else {
    what = entry.target_name ?? (entry.target_kind === 'material' ? 'A material' : 'A setup');
  }
  return typeof to === 'string' && to ? `${what} → ${to}` : what;
}
