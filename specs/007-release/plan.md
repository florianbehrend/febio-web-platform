# Implementation Plan: Releases with Changelog

**Branch**: `007-release-v0-1-0` | **Date**: 2026-12-06 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/007-release/spec.md`

**Status**: Approved (2026-12-06, together with the spec)

## Summary

A new workflow `.github/workflows/release.yml` runs on a pushed tag `vMAJOR.MINOR.PATCH` (or
by hand for an existing tag). It checks the tag, that the commit is on `main`, that
`CHANGELOG.md` has a non-empty section for the version, and that both images `sha-<commit>`
exist in GHCR. Only then does it give both images the version tag as a carbon copy
(`docker buildx imagetools create --prefer-index=false`, same digest, no rebuild), create the
GitHub release with the changelog section as its text, and deploy the version tag to staging.

The deployment reuses `deploy-staging.yml`, which becomes callable (`workflow_call`) with an
`image_tag` input; given one, it skips the build and deploys that tag. Its concurrency moves
from the workflow to the deploy job, so a release deployment and a merge deployment still
never overlap (REQ-DP-034, REQ-RL-023).

The image clean-up keeps every version that carries a release tag, the version the run has
just deployed (`--keep <tag>`), and the two newest other versions. It replaces `actions/delete-package-versions@v5` (Node.js 20, issue #35) with a small
Python script that reads the package versions from the GitHub API (`gh api`) and prints the
ones to delete.

`CHANGELOG.md` (Keep a Changelog 1.1.0) gets the content of v0.1.0 under "Unreleased";
cutting v0.1.0 is then the documented process: one pull request moves "Unreleased" to
`[0.1.0] - <date>`, and the tag is pushed on its merge commit. `docs/releasing.md` documents
the process.

## Technical Context

**Language/Version**: YAML (GitHub Actions), Bash in workflow steps, Python 3.13 (standard
library only) for the two CI helper scripts; pytest for the tests. No application code
changes.

**Primary Dependencies**: no new action and no new library. `docker buildx imagetools` comes
with `docker/setup-buildx-action@v4` (already used); `gh` is preinstalled on GitHub's runners.
`actions/delete-package-versions` is removed.

**Storage**: none in the application. GHCR packages `febio-backend` and `febio-frontend`
gain version tags; the clean-up keeps them (REQ-RL-030).

**Testing**: pytest contract tests in `backend/tests/contract/test_release.py` read the
workflows and run the two helper scripts' functions on fixed inputs (tag rule, changelog
section, changelog format, versions to delete). The real tag run can only happen after merge;
the first release (v0.1.0) is its end-to-end test (SC-001, SC-004).

**Target Platform**: GitHub Actions `ubuntu-latest`; staging VM unchanged (spec 005).

**Project Type**: CI/CD for the existing web application.

**Constraints**: GHCR quota 2 GB (ADR-012); no secrets in the repository; Actions minutes
(a release builds nothing).

## Constitution Check

| Principle | Check |
|---|---|
| I Spec first, REQ-IDs | Spec 007 approved 2026-12-06; tests named `test_req_rl_*`. |
| II Tests first | Contract tests written and seen failing before the workflow and scripts. |
| III Human approval | Spec and plan approved by the project owner; PR needs one approval. |
| IV AI features | Not affected. |
| V Architecture | No backend code changes; no new framework or library, so no ADR. The retag tool is part of buildx (ADR-012 already chose GHCR and buildx). |

## Project Structure

```text
.github/
  workflows/
    release.yml               new: tag → checks → retag → GitHub release → deploy
    deploy-staging.yml        callable with image_tag; job-level concurrency; new clean-up
    backend-ci.yml            path filter: CHANGELOG.md, release.yml
  ci/
    release.py                new: tag rule, changelog section, changelog format check
    prune_images.py           new: which package versions to delete (REQ-RL-030)
CHANGELOG.md                  new
docs/releasing.md             new: versioning rule, how to cut a release, recovery
README.md                     link to CHANGELOG.md and docs/releasing.md
backend/tests/contract/
  test_release.py             new
  test_deploy_workflow.py     concurrency and clean-up tests follow the new design
  test_workflow_actions.py    exception for delete-package-versions removed
specs/005-staging-deployment/spec.md   retention assumption points to REQ-RL-030
```

## Design decisions

See [research.md](research.md): R1 retag without rebuild, R2 reusing the deployment, R3
clean-up script instead of the Node.js 20 action, R4 changelog content and the v0.1.0 cut.
