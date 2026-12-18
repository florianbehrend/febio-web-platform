# Quickstart: Resource Ownership

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

How to check that the feature works, automatically and by hand. Each step names the
requirements it proves.

## Prerequisites

- The local stack from the repository README (`docker compose up -d --build --wait`).
- Two accounts (spec 004, [account-cli.md](../004-user-auth/contracts/account-cli.md)):

  ```bash
  docker compose exec api python -m febio_platform.app.accounts create --sign-in-name anna --display-name "Anna"
  docker compose exec api python -m febio_platform.app.accounts create --sign-in-name bert --display-name "Bert"
  ```

## Automated checks

```bash
cd backend
uv run pytest tests/contract/test_ownership_coverage.py        # every write operation is covered (REQ-OW-061)
uv run pytest -m integration -k "req_ow"                       # needs DATABASE_URL and BROKER_URL
uv run lint-imports && uv run mypy && uv run pytest --cov      # REQ-OW-062
cd ../frontend
npm run test:ci && npm run e2e -- e2e/ownership.spec.ts
```

Expected: all green. `test_ownership_coverage.py` lists each owner-only operation it found.
In PR 1 it also lists `updateMaterial` and `deleteMaterial` as "pending PR 2".

## By hand

### 1. Existing setups after the deploy (REQ-OW-006, edge case "Right after the deploy")

Before PR 1 is deployed, create a setup. Deploy PR 1 (the migration leaves the setup without an
owner), then sign in as Bert. **Expected**: the setup is in the default list with "no owner". It opens
read-only with the banner "This setup has no owner."

### 2. Only the owner changes a setup (User Story 2)

1. As Anna, create "O-ring demo", upload `Example Model v2.stp`, assign materials, fix the
   seating, move the housing and add a contact. **Expected**: the list shows Anna as owner;
   everything is editable (REQ-OW-002).
2. As Bert, open the setup list. **Expected**: "O-ring demo" is not shown. After turning on
   "Show everyone's", it is shown with owner Anna and only the duplicate action
   (REQ-OW-032, REQ-OW-035).
3. Open it. **Expected**: every input is disabled, the banner names Anna, and the 3D view
   works (REQ-OW-010, REQ-OW-033).
4. Through the API as Bert (browser developer tools, or `curl` with Bert's cookie):
   `PUT /api/v1/setups/{id}/parts/{part}/fixation` with `{"x":true,"y":true,"z":true}`.
   **Expected**: `403`, `application/problem+json`, the "Duplicate it" message. Anna's setup
   is unchanged. One `ownership_refused` event is in `docker compose logs api`, with Bert's
   account ID and no names (REQ-OW-021, REQ-OW-051).
5. Click "Duplicate" in the banner. **Expected**: the copy opens editable and appears in
   Bert's default list (REQ-OW-003).

### 3. The transfer command (User Story 4)

```bash
docker compose exec api python -m febio_platform.app.ownership transfer --unowned --to anna --only setups
docker compose exec api python -m febio_platform.app.ownership transfer --item <setup id> --to bert
docker compose exec api python -m febio_platform.app.accounts deactivate --sign-in-name bert
docker compose exec api python -m febio_platform.app.ownership transfer --from bert --to anna
docker compose exec api python -m febio_platform.app.ownership transfer --unowned --to bert   # bert is deactivated
```

**Expected**: the first three report their counts. The setup from step 1 now belongs to Anna;
the single item moves alone. The last command exits with code 1 and "is deactivated … Nothing
was changed." (REQ-OW-040 to REQ-OW-042, SC-005: a team member who did not build the feature
does this using only [contracts/ownership-cli.md](contracts/ownership-cli.md) for the transfer
and [account-cli.md](../004-user-auth/contracts/account-cli.md) of spec 004 for `deactivate`
and `list`).

### 4. Only the owner changes a material (User Story 1, PR 2)

Repeat step 2 with a material "NBR 70" in the material library: Bert sees it only with
"Show everyone's" on, can copy it and assign it to his own setup, and gets `403` for
`PUT /api/v1/materials/{id}` and `DELETE /api/v1/materials/{id}` (REQ-OW-012, REQ-OW-020,
REQ-OW-031).

### 5. Privacy (REQ-OW-050, SC-004)

Search the responses of the setup list, the setup and the material library in the browser
developer tools for Anna's sign-in name and account ID. **Expected**: neither appears; only
"Anna" as the display name.
