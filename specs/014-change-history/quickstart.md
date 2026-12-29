# Quickstart: History of Changes

How to check each pull request by hand on the local stack. Details are in
[contracts/rest-api.md](contracts/rest-api.md), [contracts/ui-screens.md](contracts/ui-screens.md)
and [data-model.md](data-model.md).

## Prerequisites

```bash
docker compose up -d --build --wait
docker compose exec api python -m febio_platform.app.accounts create --sign-in-name anna --display-name Anna
docker compose exec api python -m febio_platform.app.accounts create --sign-in-name bert --display-name Bert
```

Sign in as Anna in one browser and as Bert in a second one. Share one setup of Anna with a group
that Bert is in (spec 011), or use two sessions of one account where sharing is not there yet.

## PR A — setups

1. **Migration (REQ-CH-030)**: open a setup that existed before the migration → History shows
   "History starts here" and "No changes yet."
2. **One entry per change (REQ-CH-001, 002)**: as Bert, change a mesh size, assign a material,
   set a movement and change a friction → as Anna, open History: four entries, newest first,
   each with "Bert", the time, the version and "old → new" in the words and units of the input
   screens.
3. **No entry without a change (REQ-CH-006, 009)**: save a mesh size with the same value; send an
   invalid value → no new entry, same version.
4. **Names are kept (REQ-CH-004)**: rename the part, delete the contact → the old entries still
   show the old part name and the contact.
5. **Geometry (REQ-CH-013 to 015, 017)**: upload another geometry → one entry "Geometry file
   uploaded: <name>"; after the import one entry with both file names and "n parts (before:
   m)", marked "by processing", for the uploader. Upload a broken file → "Reading <name>
   failed"; remove the failed upload → "Failed upload removed: <name>".
6. **Since my version (REQ-CH-074)**: open the setup in both browsers, change an input as Bert,
   then another as Anna → the refusal offers "Show what changed" and lists Bert's change only.
7. **Paging (REQ-CH-072)**: with more than 50 entries, "Show older changes" loads the next page;
   the last page says "This is the oldest entry."
8. **API**: `GET /api/v1/setups/<id>/history?after_version=3&limit=2` returns at most two entries
   with `version > 3` and a `next_cursor`; an unknown id returns 404.

## PR B — materials, ownership, sharing

1. **Material (REQ-CH-011)**: change name, density and one parameter of a user material in
   separate saves → three entries with units. A predefined material offers no History.
2. **Copy (REQ-CH-007)**: copy a material → the copy's history has only "Copied from <name>".
3. **Transfer (REQ-CH-020)**:
   `docker compose exec api python -m febio_platform.app.ownership transfer --to anna --item <id>`
   → one entry "Owner: Bert → Anna", marked "by an administrator", version unchanged.
4. **Sharing (REQ-CH-021, 022)**: share the setup with a group, take it back, share again and
   delete the group → four entries, version unchanged.
5. **Deletion (REQ-CH-061)**: delete the setup → `GET …/history` returns 404 and the table
   has no rows for it.

## Automated checks

```bash
cd backend
uv run pytest tests/unit/test_history_changes.py tests/contract/test_history_declared.py \
  tests/architecture/test_history_rules.py
uv run pytest -m integration tests/integration/test_setup_history.py \
  tests/integration/test_history_per_operation.py tests/integration/test_material_history.py
cd ../frontend && npx ng test --watch=false && npx playwright test e2e/history.spec.ts
```
