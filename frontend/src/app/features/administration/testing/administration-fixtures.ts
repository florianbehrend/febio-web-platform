import type { ApiSchemas } from '../../../core/api/api-client';

type Account = ApiSchemas['AdminAccountView'];
type Entry = ApiSchemas['RecordEntryView'];

function account(name: string, change: Partial<Account> = {}): Account {
  const first = name.toLowerCase();
  return {
    account_id: `3f0c1b0e-0000-4000-8000-${first.padEnd(12, '0')}`,
    sign_in_name: `${first}@example.com`,
    display_name: `${name} Example`,
    is_active: true,
    is_administrator: false,
    must_change_password: false,
    temporary_password_expires_at: null,
    created_at: '2026-11-02T09:00:00Z',
    last_sign_in_at: '2026-12-01T08:30:00Z',
    ...change,
  };
}

/** The administrator who is signed in in the tests. */
export const CARLA = account('Carla', { is_administrator: true });
/** A second administrator. */
export const ANNA = account('Anna', { is_administrator: true });
/** A new account that still has its temporary password. */
export const DAN = account('Dan', {
  must_change_password: true,
  temporary_password_expires_at: '2026-12-16T09:00:00Z',
  last_sign_in_at: null,
});
/** A deactivated account. */
export const EMRE = account('Emre', { is_active: false });

export function entry(entryId: number, change: Partial<Entry> = {}): Entry {
  return {
    entry_id: entryId,
    created_at: `2026-12-0${(entryId % 9) + 1}T10:00:00Z`,
    actor_kind: 'administrator',
    actor_name: 'Carla Example',
    action: 'account_created',
    target_kind: 'account',
    target_name: 'Dan Example',
    details: {},
    outcome: 'done',
    reason: null,
    ...change,
  };
}

/** A 403 as every `/admin` operation answers it to a user without the role (REQ-AD-007). */
export const NOT_ALLOWED_PROBLEM = {
  type: 'about:blank',
  title: 'Not allowed',
  status: 403,
  detail: 'Only an administrator may do this.',
  code: 'not_administrator',
};

/** The session of Carla, the administrator, as `getSession` answers it (REQ-AD-008). */
export const CARLAS_SESSION: ApiSchemas['SessionView'] = {
  account: { sign_in_name: CARLA.sign_in_name, display_name: CARLA.display_name },
  expires_at: '2026-12-24T10:00:00Z',
  idle_timeout_seconds: 28800,
  is_administrator: true,
  must_change_password: false,
};
