# Configuration and Logs: History of Changes

## Configuration

No new environment variable. The page size limits (50 default, 200 maximum) are constants.

## Logs

The log events of specs 006 and 011 stay as they are (REQ-CH-081). New:

| Event | Level | Fields | When |
|-------|-------|--------|------|
| `history_read_failed` | error | `item_kind`, `item_id`, `request_id` | The read operation fails unexpectedly |

Writing an entry has no log event of its own: it is part of the change, which is already
logged with the acting account (REQ-OW-053). No event contains a value from `changes`, a name or
a file name (REQ-CH-080).
