# REST API Changes: History of Changes

All paths are under `/api/v1`, protected by the session (`include_protected`), and errors are
Problem Details (REQ-BF-005). `backend/openapi.json` and `frontend/src/app/core/api/schema.d.ts`
are regenerated in each PR.

## New operations

| Operation | Path | PR | Requirement |
|-----------|------|----|-------------|
| `listSetupHistory` | `GET /setups/{setup_id}/history` | A | REQ-CH-040, REQ-CH-041 |
| `listMaterialHistory` | `GET /materials/{material_id}/history` | B | REQ-CH-040, REQ-CH-044 |

Both are read operations: they need no version, are open to every signed-in user and are not in
`ITEM_WRITE_REQUESTS`.

### Query parameters

| Name | Type | Meaning |
|------|------|---------|
| `limit` | integer 1–200, default 50 | Entries per page |
| `cursor` | string, optional | `next_cursor` of the previous page |
| `after_version` | integer ≥ 1, optional | Only entries with a version above this one (research R8) |

### Response 200

```json
{
  "entries": [
    {
      "version": 9,
      "kind": "changed",
      "source": "request",
      "changed_by": "Bert",
      "changed_by_deactivated": false,
      "changed_by_me": false,
      "changed_at": "2026-12-29T10:15:00Z",
      "changes": [
        {"field": "contact.friction", "subject": {"part_a": "Housing", "part_b": "Seal"},
         "old": 0.05, "new": 0.1, "unit": null}
      ]
    }
  ],
  "next_cursor": "8812"
}
```

- `changed_by` is the display name, or null for source `system` and for entries made with a
  server command (source `administrator` without an account). No account
  identifier and no sign-in name is returned (REQ-CH-042).
- `next_cursor` is null on the last page.
- Entries are ordered newest first.

### Other answers

| Status | When |
|--------|------|
| 404 | The setup or material does not exist (REQ-CH-043) |
| 422 | `limit`, `cursor` or `after_version` is not valid |
| 200 with no entries | A predefined material (REQ-CH-044) |

## Changed answer

The 412 answer of spec 011 (REQ-GR-053) gains the extension member `changes_since` (integer ≥ 0):
the number of entries with a version above the one the request named (REQ-CH-045), the same
set that `after_version` returns.

## Not offered

No operation restores a version, sets an input back from an entry, or changes or deletes an entry
(REQ-CH-050, REQ-CH-051).
