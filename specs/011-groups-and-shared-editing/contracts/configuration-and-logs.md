# Configuration and Logs: Groups and Shared Editing

## Configuration

No new environment variables.

## Log events

structlog, `snake_case`, IDs only, never names, sign-in names or request bodies (ADR-004,
REQ-GR-111 … REQ-GR-114).

| Event | Level | Fields | PR |
|-------|-------|--------|----|
| `version_conflict` | info | `account_id`, `item_kind`, `item_id`, `expected_version`, `current_version` | 1 |
| `version_missing` | info | `account_id`, `item_kind`, `item_id` | 1 |
| `group_created` | info | `account_id`, `group_id` | 2 |
| `group_renamed` | info | `account_id`, `group_id` | 2 |
| `group_deleted` | info | `account_id`, `group_id` (no counts: `groups` sits below the features and cannot see their sharing tables, research R1, R11; the administrator command logs counts in `groups_admin_command`) | 2 |
| `group_member_added` | info | `account_id`, `group_id`, `member_id` | 2 |
| `group_member_removed` | info | `account_id`, `group_id`, `member_id`, `left` (bool) | 2 |
| `group_manager_changed` | info | `account_id`, `group_id`, `member_id`, `manager` (bool) | 2 |
| `group_change_refused` | warning | `account_id`, `group_id`, `reason` (`not_manager`, `last_manager`) | 2 |
| `item_shared` | info | `account_id`, `item_kind`, `item_id`, `group_id` | 2, 3 |
| `item_unshared` | info | `account_id`, `item_kind`, `item_id`, `group_id`, `by_manager` (bool) | 2, 3 |
| `ownership_refused` *(existing)* | warning | + `member` (bool), `need` (`change`, `delete`, `share`) | 2 |
| `groups_admin_command` | info | `subcommand`, `group_id`, `account_id` or `item_id`, counts | 2 |

The existing `*_changed` events of spec 003 gain `version` (the new version).
