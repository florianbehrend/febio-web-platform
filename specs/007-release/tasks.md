# Tasks: Releases with Changelog

**Input**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md)

Tests come first (Principle II): T002 to T004 are written and seen failing before T005 to T010.

## Phase 1: Setup

- [x] T001 Spec and plan approved by the project owner (2026-12-06); `Status` set in both files.

## Phase 2: Tests first

- [x] T002 [P] `backend/tests/contract/test_release.py`: tag rule (REQ-RL-001), changelog
  section and format (REQ-RL-003, REQ-RL-040, REQ-RL-041, REQ-RL-044), clean-up selection
  (REQ-RL-030), and the order and content of the release workflow (REQ-RL-002, REQ-RL-004,
  REQ-RL-005, REQ-RL-006, REQ-RL-010 to REQ-RL-012, REQ-RL-020, REQ-RL-022).
- [x] T003 [P] `backend/tests/contract/test_deploy_workflow.py`: callable with `image_tag`, build
  skipped for a given tag, job-level concurrency (REQ-RL-020, REQ-RL-023), clean-up by script
  and failing visibly (REQ-RL-030, REQ-RL-031).
- [x] T004 [P] `backend/tests/contract/test_workflow_actions.py`: no exception for Node.js 20
  actions any more (REQ-RL-032).

## Phase 3: User Stories 1 and 2 (cut a release, refuse a wrong one)

- [x] T005 `.github/ci/release.py`: `tag`, `notes` and `check` commands.
- [x] T006 `.github/workflows/release.yml`: checks, retag with digest comparison, GitHub
  release, deployment through `deploy-staging.yml`.
- [x] T007 `.github/workflows/deploy-staging.yml`: `workflow_call` with `ref` and `image_tag`;
  build only without `image_tag`; concurrency on the job.

## Phase 4: User Story 4 (keep released images)

- [x] T008 `.github/ci/prune_images.py` and the clean-up steps in `deploy-staging.yml`, replacing
  `actions/delete-package-versions`.

## Phase 5: User Stories 3 and 5 (changelog, documentation)

- [x] T009 `CHANGELOG.md` with the content of v0.1.0 under "Unreleased" (research R4).
- [x] T010 `docs/releasing.md`, links from `README.md`; spec 005 retention assumption;
  `CHANGELOG.md` and `release.yml` in the backend CI path filter.

- [x] T013 Review of pull request 62: build the images in a job outside the `deploy-staging`
  group (REQ-RL-023); deploy a release only while its commit is the head of `main`
  (REQ-RL-024); the run summary reports a skipped deployment (REQ-RL-022); contract tests and
  `docs/releasing.md` recovery table.

- [x] T014 Second review of pull request 62, tests first: in `deploy-staging.yml` the build job
  says whether its commit is still the head of `main`, and the deployment job joins the
  `deploy-staging` group only then and checks again after the wait; a run by hand deploys what
  it is given (REQ-RL-024, REQ-RL-025). `prune_images.py --keep <tag>` always keeps the
  deployed version (REQ-RL-030). Contract tests in `test_deploy_workflow.py` and
  `test_release.py`; `docs/releasing.md` updated.

## Phase 6: Release v0.1.0 (after merge, by a maintainer)

- [x] T011 Pull request that moves "Unreleased" to `[0.1.0] - <date>`; after its merge and
  staging deployment, push `v0.1.0` on the merge commit; check the release page, the image
  digests (SC-004) and staging (SC-001). Record the result here.
  - Result (2026-12-23): pull request 142 merged as 2c9cf9e and deployed to staging, then
    tagged `v0.1.0`. Release run 51380730445 passed every step. The release page has the
    changelog section. Both images got the version tag with the digest of `sha-2c9cf9e…`,
    compared by the run (backend `sha256:504717c9…`, frontend `sha256:6f5c41e9…`). Nothing
    was rebuilt. Staging deployed `v0.1.0`; the smoke test passed and the health endpoint
    reports `ok`.
- [ ] T012 A second team member reads `docs/releasing.md` and cuts the next release or a dry run
  (SC-006).
