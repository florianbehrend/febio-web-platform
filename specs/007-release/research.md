# Research: Releases with Changelog

## R1 Retag the commit's images instead of rebuilding

- **Decision**: `docker buildx imagetools create --prefer-index=false --tag <repo>:vX.Y.Z
  <repo>:sha-<commit>`, then compare both digests with `docker buildx imagetools inspect
  --format '{{.Manifest.Digest}}'` and fail if they differ (SC-004).
- **Why**: the images are built single-platform without provenance (spec 005), so each tag
  points to one image manifest. With a single source, `--prefer-index=false` makes a carbon
  copy of that manifest instead of wrapping it in a new index, so the digest stays the same and
  nothing is pulled or built. buildx comes with `docker/setup-buildx-action`, which the
  deployment already uses.
- **Alternatives**: rebuild on the tag (costs minutes, and the image is not the one tested on
  staging); `docker pull/tag/push` (pulls ~400 MB, digest not guaranteed); `skopeo` or `crane`
  (another tool to install and pin).
- **Existence check**: `imagetools inspect` on `sha-<commit>` fails if the tag does not exist;
  this is the check of REQ-RL-004.

## R2 Deploy the release through `deploy-staging.yml`

- **Decision**: `deploy-staging.yml` also runs as a reusable workflow (`workflow_call`) with
  inputs `ref` and `image_tag`. With `image_tag` set it skips the image build and deploys that
  tag with the unchanged `deploy.sh`, smoke test and clean-up. `release.yml` calls it with
  `secrets: inherit` after creating the release.
- **Concurrency**: today the group `deploy-staging` is set on the workflow. A called workflow's
  workflow-level group would join the caller's run, so the group moves to the deploy job. Push,
  hand-started and release deployments all use the job group `deploy-staging` and wait for each
  other (REQ-DP-034, REQ-RL-023). `release.yml` has its own workflow group `release`
  (REQ-RL-006).
- **Build outside the group** (review of pull request 62): GitHub keeps only one pending job
  per group and cancels the older pending one, also with `cancel-in-progress: false`. With
  build and deployment in one grouped job, a release deployment could cancel a pending merge
  deployment before its `sha-<commit>` images were built, and a later release of that commit
  would fail REQ-RL-004. The images are therefore built in a job `build` without a group; only
  the job `deploy` (SSH, `deploy.sh`, smoke test, clean-up) has the group. A cancelled
  deployment still leaves its images.
- **Only the head of main is deployed** (REQ-RL-024): a release deployment is only cancelled
  by a newer merge, so by the time anyone re-runs it, `main` has moved on. Deploying the tag
  then would put an older version back on staging (the smoke test passes, nobody notices), or
  stop at `alembic upgrade head` with "Can't locate revision" when `main` has a newer
  migration. The release job therefore compares the tagged commit with `origin/main` and
  deploys only if they are equal; otherwise it says so and the next merge deploys `main`.
- **The same check for every deployment, before and after the wait** (REQ-RL-024, REQ-RL-025;
  second review of pull request 62): builds run in parallel outside the group, so they finish
  out of merge order. The build job ends with the head-of-main check, and the deploy job runs
  only if it passed, so a stale deployment never joins the group, where it would cancel the
  newer pending one. The deploy job repeats the check as its first step after the wait, which
  also covers a release whose own check ran before it waited. `git ls-remote origin
  refs/heads/main` reads the head without a fetch. A run by hand ("Deploy staging", no image
  tag) deploys what it is given; the condition tests `inputs.image_tag`, because in a called
  workflow `github.event_name` is the caller's, and a tag push is also `push`.
- **Not set up yet**: the deploy job keeps `if: vars.STAGING_HOST != ''`; the release workflow
  adds a notice when the variable is missing (REQ-RL-022).

## R3 Clean-up script instead of `actions/delete-package-versions`

- **Decision**: `.github/ci/prune_images.py` reads package versions as JSON lines
  (`gh api --paginate /users/<owner>/packages/container/<name>/versions --jq '.[]'`) and prints
  the IDs to delete: keep every version with a tag matching `^v\d+\.\d+\.\d+$`, keep the two
  newest other versions by `created_at`, delete the rest. The workflow deletes them with
  `gh api -X DELETE`. A failure fails the run (REQ-RL-031).
- **Why**: `delete-package-versions` cannot keep versions by tag for container packages (its
  `ignore-versions` matches version names, which are digests), and it is the last action on
  Node.js 20 (issue #35).
- **Owner type**: the repository belongs to a user account; the script's caller uses the
  `/users/<owner>` path. Moving the repository to an organisation would change it to
  `/orgs/<owner>` (noted in `docs/releasing.md`).
- **Permissions**: `GITHUB_TOKEN` with `packages: write`, as before.

## R4 Changelog content and the v0.1.0 cut

- **Decision**: `CHANGELOG.md` follows Keep a Changelog 1.1.0. This pull request adds the
  content of v0.1.0 under "Unreleased": specs 001 to 005 as merged, with their REQ-ID ranges;
  spec 006 only as a planned change. Cutting v0.1.0 is the documented process: a short pull
  request renames "Unreleased" to `[0.1.0] - <date>` and adds a new empty "Unreleased"; after
  its merge and staging deployment, the tag is pushed on the merge commit.
- **Why**: the release date and the exact content are only known when the tag is cut (#57 may
  still merge before the mid-term).
- **Format check (REQ-RL-044)**: `release.py check` validates the headings (Unreleased first,
  `## [X.Y.Z] - YYYY-MM-DD`, versions descending, only Keep a Changelog groups). It runs in the
  contract tests, which run on every pull request that changes `CHANGELOG.md` (path filter).
