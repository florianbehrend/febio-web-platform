# Quickstart: Validating Groups and Shared Editing

Run after each PR. Details of requests and screens: [contracts/](contracts/).

## Prerequisites

```bash
docker compose up -d --build --wait
for n in anna bert clara dora; do
  docker compose exec api python -m febio_platform.app.accounts create \
    --sign-in-name $n --display-name "${n^}"
done
```

Sign in as each user in a separate browser profile (or use `curl` with a cookie jar per user).

## Automated checks

```bash
cd backend
uv run pytest tests/unit tests/contract tests/architecture     # access table, coverage of operations
uv run pytest -m integration -k "req_gr"                        # needs DATABASE_URL and BROKER_URL
uv run lint-imports                                             # groups layer and private internals
cd ../frontend && npm test && npx playwright test groups sharing version
```

Expected: all green; the contract test lists no uncovered operation (REQ-GR-122).

## PR 1: version check (User Story 1)

1. As Anna, create a setup and open it in two tabs.
2. In tab 1 rename a part. In tab 2, without reloading, change a fixation.
3. Expected: tab 2 shows "You changed this setup in another tab or window at …. Your change was
   not saved." and **Discard my changes and reload**; the fixation is unchanged in the stored
   setup.
4. `curl -X PATCH …/setups/{id}` without `If-Match` → 428; with `If-Match: "1"` after a change →
   412 with `current_version`.
5. As Clara, the same request without `If-Match` → 403 with today's message (not 428).

## PR 2: groups and shared setups (User Stories 2, 3, 5, 6)

1. As Anna, open **Groups**, create "O-ring team", add Bert, make Bert a manager.
2. As Clara, open the group: members visible, no manager actions; `PATCH /groups/{id}` → 403.
3. As Anna, share a setup with "O-ring team" from the setup list.
4. As Bert, with "Show everyone's" off, the setup is listed with "Shared with: O-ring team";
   change a contact → stored, "Last changed by Bert"; **Delete** and **Share** not offered;
   `DELETE /setups/{id}` → 403 "Only the owner can delete this setup."
5. As Clara and Dora, any change → 403 identical to spec 006.
6. As Anna, unshare; Bert's next change → 403 and the workspace turns read-only.
7. As Anna, add Dora as a plain member. Deactivate Anna and Bert (the managers). Run
   `python -m febio_platform.app.groups make-manager --group ID --account clara` → fails, Clara
   is not a member, nothing changes. Run it with `--account dora` → Dora can manage the group.
8. Delete the group from its page: the confirmation states the counts; the setup stays Anna's.

## PR 3: shared materials (User Story 4)

Repeat PR 2 steps 3–6 with a material in the library. Additionally: **Share** is not offered for
predefined materials and materials without an owner; `PUT /materials/{steel}/shares/{group}` →
422.
