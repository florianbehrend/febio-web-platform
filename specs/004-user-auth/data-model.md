# Data Model: User Authentication

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Research**: [research.md](research.md)

Three new tables, created by Alembic revision `0002_create_identity_tables` (revises `0001`).
All are owned by the `identity` module; no other module reads them directly.

## account

A person who may sign in (spec Key Entity "User account").

| Column | Type | Null | Default | Rule |
|---|---|---|---|---|
| `id` | `uuid` | no | generated in Python (`uuid4`) | primary key `pk_account` |
| `sign_in_name` | `text` | no | — | stored normalised: trimmed, lower case (REQ-AU-004); unique `uq_account_sign_in_name`; 3–254 characters; no control characters |
| `display_name` | `text` | no | — | trimmed; 1–100 characters; no control characters |
| `password_hash` | `text` | no | — | Argon2id PHC string (`$argon2id$v=19$...`) (REQ-AU-026, ADR-010) |
| `is_active` | `boolean` | no | `true` | `false` = deactivated (REQ-AU-050) |
| `created_at` | `timestamptz` | no | `now()` | |
| `updated_at` | `timestamptz` | no | `now()` | set on every change |
| `password_changed_at` | `timestamptz` | no | `now()` | set on create, set-password and change-password |
| `last_sign_in_at` | `timestamptz` | yes | `NULL` | set on successful sign-in (REQ-AU-054) |

Constraints:

- `ck_account_sign_in_name_normalised`: `sign_in_name = lower(btrim(sign_in_name))`
- `ck_account_sign_in_name_length`: `char_length(sign_in_name) BETWEEN 3 AND 254`
- `ck_account_display_name_length`: `char_length(display_name) BETWEEN 1 AND 100`

Lower-casing uses Python `str.casefold()` before storage; the database check uses `lower()`
as a safety net. Names are compared only in their normalised form.

### Password rules (REQ-AU-052)

Checked in Python before hashing, for `create`, `set-password` and change password. They are
never stored and never logged:

| Rule ID | Rule | Message |
|---|---|---|
| `too_short` | at least 12 characters (Unicode code points) | "The password must have at least 12 characters." |
| `too_long` | at most 128 characters | "The password must have at most 128 characters." |
| `same_as_sign_in_name` | not equal to the normalised sign-in name (compared case-insensitively) | "The password must not be the sign-in name." |

There are no composition rules and no expiry (spec assumptions).

### State

```text
            create
   (none) ─────────▶ active ──deactivate──▶ deactivated
                       ▲                        │
                       └────── reactivate ──────┘
```

- **deactivate**: in one transaction, sets `is_active = false` and ends all open sessions with
  reason `account_deactivated` (REQ-AU-024).
- **set-password** (administrator): replaces the hash and ends all open sessions with reason
  `password_set`.
- **change password** (user): replaces the hash and ends all open sessions except the current
  one with reason `password_changed` (REQ-AU-028).
- Accounts are never deleted in this feature. Later ownership data references them.

## user_session

Proof that a user signed in on one browser (spec Key Entity "Session"). It is called
`user_session` so that it is not confused with SQLAlchemy's `Session`.

| Column | Type | Null | Default | Rule |
|---|---|---|---|---|
| `id` | `uuid` | no | `uuid4` | primary key `pk_user_session`; used in logs instead of the secret |
| `account_id` | `uuid` | no | — | FK → `account.id` `ON DELETE CASCADE` |
| `token_hash` | `bytea` | no | — | SHA-256 of the session secret, 32 bytes; unique `uq_user_session_token_hash` |
| `created_at` | `timestamptz` | no | `now()` | |
| `last_seen_at` | `timestamptz` | no | `now()` | updated at most once per 60 s (research R7) |
| `expires_at` | `timestamptz` | no | — | `created_at + SESSION_MAX_LIFETIME_SECONDS` |
| `ended_at` | `timestamptz` | yes | `NULL` | set exactly once |
| `end_reason` | `text` | yes | `NULL` | see below |

Constraints and indexes:

- `ck_user_session_token_hash_length`: `octet_length(token_hash) = 32`
- `ck_user_session_end_reason`: `end_reason IS NULL OR end_reason IN ('signed_out',
  'idle_timeout', 'max_lifetime', 'account_deactivated', 'password_set',
  'password_changed')`
- `ck_user_session_ended_consistent`: `(ended_at IS NULL) = (end_reason IS NULL)`
- `ix_user_session_open_by_account` on `(account_id)` `WHERE ended_at IS NULL`, used when all
  sessions of an account are ended

### State

```text
             sign-in
   (none) ───────────▶ open ──┬── sign-out ───────────────▶ ended(signed_out)
                              ├── idle > timeout ─────────▶ ended(idle_timeout)
                              ├── now ≥ expires_at ───────▶ ended(max_lifetime)
                              ├── account deactivated ────▶ ended(account_deactivated)
                              ├── administrator password ─▶ ended(password_set)
                              └── user changes password ──▶ ended(password_changed)   (other sessions only)
```

Ending is a conditional `UPDATE ... SET ended_at = now(), end_reason = :r WHERE ended_at IS
NULL`, so an ended session never changes again and never becomes valid (REQ-AU-023). Each
transition writes one `session_ended` log entry (REQ-AU-062).

A session is **valid** when `ended_at IS NULL`, the account is active, `now < expires_at` and
`now − last_seen_at ≤ SESSION_IDLE_TIMEOUT_SECONDS` (research R7).

## sign_in_failure

What the rate limiter counts (spec Key Entity "Sign-in attempt record"). Only failures are
stored. Successes and rate-limited refusals are not stored (research R5).

| Column | Type | Null | Default | Rule |
|---|---|---|---|---|
| `id` | `bigint` identity | no | generated | primary key `pk_sign_in_failure` |
| `name_key` | `bytea` | no | — | SHA-256 of the normalised sign-in name, 32 bytes; never the name itself |
| `client_address` | `text` | no | — | IP address as seen by the API (research R5) |
| `attempted_at` | `timestamptz` | no | `now()` | |

Indexes: `ix_sign_in_failure_name_key_time` on `(name_key, attempted_at)`,
`ix_sign_in_failure_address_time` on `(client_address, attempted_at)`,
`ix_sign_in_failure_time` on `(attempted_at)` for clean-up.

Rows older than `SIGN_IN_FAILURE_WINDOW_SECONDS` are deleted in the same transaction as each
new insert. A wrong current password on password change inserts a row with the account's
`name_key` (REQ-AU-029).

## API views (Pydantic, `identity/schemas.py`)

Shapes are defined in [contracts/openapi.yaml](contracts/openapi.yaml). None of them has a
password, hash or session secret field (REQ-AU-064).

| Schema | Fields | Used by |
|---|---|---|
| `SignInRequest` | `sign_in_name` (1–254 chars), `password` (1–1024 chars, `SecretStr`) | `POST /api/v1/auth/session` |
| `AccountView` | `sign_in_name`, `display_name` | sign-in response, `GET /api/v1/auth/session` (REQ-AU-015) |
| `SessionView` | `account` (`AccountView`), `expires_at`, `idle_timeout_seconds` | `GET /api/v1/auth/session`, sign-in response |
| `ChangePasswordRequest` | `current_password`, `new_password` (each 1–1024 chars, `SecretStr`) | `POST /api/v1/auth/password` |

Request limits (1024) are larger than the password rule (128) on purpose. A too-long password
reaches the rule check and gets the rule message (REQ-AU-052) instead of a generic validation
error. The limit only protects the server from huge bodies.

Internal (not in the API): `AccountRecord` (for the CLI list: sign-in name, display name,
active, created, last sign-in) and `CurrentAccount` (id, sign-in name, display name, session
id), which is stored on `request.state` by `require_session`.

## Relationships

```text
account 1 ──── * user_session
sign_in_failure   (no foreign key: unknown names must behave like known ones, REQ-AU-042)
job               (unchanged; no owner column, ownership is out of scope)
```
