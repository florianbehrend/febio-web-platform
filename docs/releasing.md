# Releasing

How to cut a release of the FEBio web platform (spec 007, REQ-RL-043). The release workflow is
`.github/workflows/release.yml`; what changed per version is in [CHANGELOG.md](../CHANGELOG.md).

## Versioning rule

- Versions are `MAJOR.MINOR.PATCH` ([Semantic Versioning](https://semver.org)); the tag is
  `v` plus the version, for example `v0.1.0`.
- While the platform is in development the major version stays `0`: a new **minor** version per
  milestone (M1 mid-term → `0.1.0`, M2 final → `0.2.0`), a **patch** version for fixes only.
- Only tags of exactly this form start a release; `v0.1`, `0.1.0` or `v0.1.0-rc` do not.

## Cut a release

1. **Changelog**: in a pull request, rename `## [Unreleased]` to `## [X.Y.Z] - YYYY-MM-DD`
   (today's date) and add a new, empty `## [Unreleased]` above it. Check that the section lists
   exactly what is merged; every "Added" entry names its spec and REQ-ID range. CI checks the
   format.
2. **Merge** the pull request. The merge deploys that commit to staging and builds its images
   (`sha-<commit>`). Wait until "Deploy staging" is green.
3. **Tag** the merge commit and push the tag:

   ```bash
   git switch main && git pull
   git tag vX.Y.Z
   git push origin vX.Y.Z
   ```

4. **Watch** the run "Release" in the Actions tab. It
   - checks the tag, that the commit is on `main`, the changelog section and the images;
   - gives the commit's backend and frontend images the version tag, without rebuilding them
     (same digest);
   - creates the GitHub release `vX.Y.Z` with the changelog section as its text;
   - deploys `vX.Y.Z` to staging (migrations first) and runs the smoke test, but only if the
     tagged commit is still the head of `main`, also after waiting for a running deployment.
     If `main` has moved on, the deployment is skipped, so staging keeps the newer version.

The run's summary lists the images, the release and the deployment. The next merge to `main`
replaces the release on staging as usual; the released images stay in the registry.

## When the release run fails

| Message | Cause | What to do |
|---|---|---|
| "... is not a release tag" | The tag has another form. | Delete it (`git push origin :refs/tags/<tag>`) and push a correct one. |
| "... Releases are cut from main" | The tagged commit is not on `main`. | Delete the tag; tag a commit of `main`. |
| "CHANGELOG.md has no entries for X.Y.Z" | No (or an empty) section for the version at the tagged commit. | Delete the tag; add the section by pull request (step 1); tag the new merge commit. |
| "... sha-<commit> does not exist; deploy that commit to staging first" | The commit's images were not built yet, or were removed by the clean-up. | Wait for "Deploy staging", or start it by hand (Actions, "Deploy staging", "Run workflow" with the commit); then run "Release" by hand with the tag. |
| "... exists and is not the image of ..." | The version tag already points to other images. | Do not reuse a version number; release the next patch version. |
| A step after the images failed (release page, deployment) | For example a network error. | Run "Release" by hand with the same tag. Steps that are done are skipped; an existing release is left unchanged. |
| The job "Deploy the release to staging" was cancelled | A merge deployment was queued after it; GitHub keeps only one waiting deployment. | Nothing to do: the release (images and release page) is complete, and the merge deploys the newer `main`. Do not re-run "Release" for the deployment; it would skip it anyway because `main` has moved on. |
| "main has moved on since vX.Y.Z; ... the deployment is skipped" | A merge reached `main` before the release run got to the deployment. | Nothing to do; the release is complete and staging runs the newer `main`. |
| "main has moved on to ...; ... is not deployed" in "Deploy staging" | A newer merge reached `main` while this commit was built or waited for another deployment (REQ-RL-024, REQ-RL-025). | Nothing to do; the newer merge deploys `main`. To put this commit on staging anyway, run "Deploy staging" by hand with the commit. |

"Run by hand": Actions, "Release", "Run workflow", enter the tag (for example `v0.1.0`).

If the staging instance is not set up yet (spec 005, quickstart S8-S9), the release is still
published and the run notes that the deployment was skipped.

## Images that are kept

Every deployment removes old image versions so that the private registry stays within its
2 GB quota (ADR-012). It keeps every released version (`vX.Y.Z`), the version it has just
deployed, and the two newest other versions of each image (REQ-RL-030). Should the repository move to an organisation, the
clean-up in `deploy-staging.yml` must use `/orgs/<owner>` instead of `/users/<owner>`.
