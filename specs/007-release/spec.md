# Feature Specification: Releases with Changelog

**Feature Branch**: `007-release-v0-1-0`

**Created**: 2026-12-06

**Status**: Approved (2026-12-06)

**Input**: User description: "Release v0.1.0 with changelog and published images (GitHub issue #24). Course minimum: \"releases with changelogs\". Acceptance from the issue: CHANGELOG.md in Keep a Changelog format with v0.1.0 listing what is merged (specs 001 to 006 with REQ-ID ranges); a release workflow in .github/workflows/ that runs on a version tag, publishes the backend and frontend images to GitHub Container Registry and creates the GitHub release with the changelog section; the staging instance (spec 005, ADR-012) runs the published v0.1.0 images; the release process (versioning rule, how to cut a release) is documented. Proposed decisions: a release promotes the images already built and tested for that commit on main instead of rebuilding; the tag must be vMAJOR.MINOR.PATCH, point to a commit on main and have a changelog section; release images are never removed by the staging retention rule, which keeps every release plus the two newest other versions and replaces the last node20 action (#35); after publishing, the release is deployed to staging through the existing deploy path; one environment only. Out of scope: automatic version bumps, release notes generated from commits, signing images."

## Clarifications

### Session 2026-12-06

These decisions were made while writing the spec. Reviewers should challenge them before
approving; changing one later changes the workflows and their tests.

- Q: Does a release build its images again, or reuse the ones built for that commit? → A: It
  reuses them. Every merge to main already builds and deploys images named after the commit
  (spec 005, REQ-DP-030). A release gives exactly those images the version as an extra name, so
  the released images are the ones that ran on staging. If they no longer exist, the release
  fails with a reason and publishes nothing.
- Q: Which tags start a release? → A: Only `vMAJOR.MINOR.PATCH` (Semantic Versioning, `0.y.z`
  while the platform is in development), on a commit that is on the main branch, with a matching
  section in the changelog. Anything else fails before anything is published.
- Q: The staging clean-up keeps only the last two image versions (spec 005). Would it delete a
  release? → A: Today, yes. The clean-up changes so that it keeps every released version plus
  the two newest other versions. It no longer uses the action that still runs on Node.js 20
  (issue #35).
- Q: Does a release go to staging? → A: Yes, through the existing deployment (migrations
  first, REQ-DP-032, REQ-DP-033), with the version as the image name. There is no second
  environment (spec 005).

### Session 2026-12-14 (review of pull request 62)

- Q: The images are built outside the deployment group, so merge deployments reach the group in
  the order their builds finish. Can staging go back to an older commit? → A: No. A deployment
  started by a merge to `main` or by a release deploys only while its commit is still the head
  of `main`: checked when its images are ready, before it joins the group, and again after it
  has waited there. Otherwise it is skipped with a notice and the run succeeds (REQ-RL-024,
  REQ-RL-025). A deployment started by hand deploys the commit it is given.
- Q: Can the clean-up remove the image that staging runs? → A: No. Besides the released
  versions and the two newest others, it always keeps the version the run has just deployed
  (REQ-RL-030).

## User Scenarios & Testing *(mandatory)*

The users of this feature are the team members who cut releases ("maintainer" below), and the
course supervisors and the project partner, who read what a version contains and see it running
("reader" below).

### User Story 1 - Cut a release by pushing a version tag (Priority: P1)

A maintainer updates the changelog for the new version, merges that change to main, waits for
the staging deployment of that commit, and pushes the tag `v0.1.0` on it. Without further steps,
the backend and frontend images of that commit become available under the version `0.1.0`, a
release named `v0.1.0` appears in the repository with that version's changelog section as its
text, and the staging instance runs the released version.

**Why this priority**: "Releases with changelogs" is a course minimum and is graded at the
mid-term on 2026-12-16. This story alone delivers v0.1.0.

**Independent Test**: On a test repository or a pre-release tag, push a tag on a commit of main
that has a changelog section; check the image names in the registry, the release page and the
version shown by the staging instance.

**Acceptance Scenarios**:

1. **Given** a commit on main whose images were built and that has a changelog section for
   `0.1.0`, **When** the maintainer pushes the tag `v0.1.0` on it, **Then** the backend and the
   frontend image of that commit are also published as `v0.1.0`, unchanged.
2. **Given** the images are published, **When** the release run continues, **Then** a release
   `v0.1.0` exists in the repository whose text is the changelog section for `0.1.0`.
3. **Given** the release is published, **When** the release run finishes, **Then** the staging
   instance runs the `v0.1.0` images, its migrations were applied first, and it reports the
   commit of the tag.
4. **Given** a release run, **When** it finishes, **Then** the maintainer sees in the run which
   images, which release and which deployment it produced.

---

### User Story 2 - Refuse a wrong release before publishing anything (Priority: P1)

A maintainer pushes a tag by mistake: a typo in the version, a tag on a feature branch, a
version without a changelog entry, or a commit whose images were never built. The release run
fails at once with a reason that says what to fix, and nothing is published or deployed.

**Why this priority**: A published release cannot silently be taken back; a wrong one confuses
readers and the graders. The checks must come before any publishing step.

**Independent Test**: Push each kind of wrong tag in a test run and check that the run fails
with the expected reason, and that no image name, release or deployment was created.

**Acceptance Scenarios**:

1. **Given** a tag that is not `vMAJOR.MINOR.PATCH` (for example `v0.1`, `0.1.0`, `v0.1.0-rc`),
   **When** it is pushed, **Then** no release run publishes anything.
2. **Given** a correct tag on a commit that is not on main, **When** it is pushed, **Then** the
   run fails, says that releases are cut from main, and publishes nothing.
3. **Given** a correct tag whose version has no section in the changelog, **When** it is
   pushed, **Then** the run fails, names the missing section, and publishes nothing.
4. **Given** a correct tag on a commit whose images do not exist (never built, or removed),
   **When** it is pushed, **Then** the run fails, says to deploy that commit to staging first,
   and publishes nothing.
5. **Given** a version that has already been released, **When** its tag is pushed again,
   **Then** the existing release and its images are not changed.

---

### User Story 3 - Read what a version contains (Priority: P1)

A supervisor or a designer at the project partner opens the changelog or the release page and sees,
per version, what was added, changed or fixed, with the specs and REQ-ID ranges behind each
entry, and the date of the release.

**Why this priority**: The changelog is the part of the course minimum that readers see. It also
lets the team say in the mid-term presentation what v0.1.0 contains.

**Independent Test**: Open `CHANGELOG.md` and the release page of v0.1.0; check that every
entry names its spec and REQ-ID range, and that the release page text equals the changelog
section.

**Acceptance Scenarios**:

1. **Given** the repository, **When** a reader opens the changelog, **Then** it follows the
   "Keep a Changelog" structure: newest version first, an "Unreleased" section at the top, and
   per version the groups Added, Changed, Fixed (only those that have entries) with the release
   date.
2. **Given** the v0.1.0 section, **When** a reader reads it, **Then** every feature entry names
   its spec and its REQ-ID range, and the section lists exactly the features merged at the
   tagged commit.
3. **Given** a released version, **When** a reader opens its release page, **Then** its text is
   that version's changelog section.

---

### User Story 4 - Keep released images while the registry stays within its quota (Priority: P2)

Every merge to main publishes new images, and the staging clean-up removes older ones so that
the private registry stays within its 2 GB quota (ADR-012). Released images survive this
clean-up, so a released version can always be deployed again.

**Why this priority**: Without it, the second merge after a release deletes the released images,
and the release can no longer be deployed or inspected. It matters from the first merge after
v0.1.0, so it ships with the release, but it is not needed for the first release run itself.

**Independent Test**: After a release, merge two changes to main; check that the released images
still exist and that only the two newest other versions remain besides them.

**Acceptance Scenarios**:

1. **Given** a released version and several later merges, **When** the clean-up runs, **Then**
   the released images remain, together with the two newest other versions, and every other
   version is removed.
2. **Given** the clean-up fails, **When** the deployment run ends, **Then** the run is reported
   as failed (as in spec 005), so the quota does not fill up unnoticed.
3. **Given** the clean-up, **When** it runs, **Then** no step of the deployment uses an action
   that runs on Node.js 20 (issue #35).

---

### User Story 5 - Know how to cut the next release (Priority: P2)

A team member who has never cut a release follows the documented steps and releases the next
version without help.

**Why this priority**: The course runs until 2027-02-03 with at least one more release (M2).
Without written steps, only the person who built this can release.

**Independent Test**: A second team member follows the documentation for a later release (or a
dry run on a pre-release tag that is then deleted) and records any deviation.

**Acceptance Scenarios**:

1. **Given** the documentation, **When** a team member reads it, **Then** it states the
   versioning rule, the steps to cut a release, what the release run does, and how to recover
   from each failure of User Story 2.

---

### Edge Cases

- **Tag pushed before the commit's staging deployment finished**: the images may not exist yet;
  the run fails as in User Story 2, scenario 4. The maintainer pushes the tag again later
  (delete and recreate it) or starts the release run again by hand.
- **The commit's images were already removed by the clean-up** (an older commit): the run fails;
  the maintainer deploys that commit to staging by hand first (REQ-DP-031), which builds its
  images again, then reruns the release.
- **Two tags pushed at once**: releases run one at a time, and each deploys its own version; the
  newer push deploys last. Deployments still never overlap (REQ-DP-034).
- **A merge to main after the release**: the next deployment replaces the released version on
  staging with the newer commit, as before. The released images stay available (User Story 4).
- **A release run fails after publishing the images but before the release page**: rerunning
  the release for the same tag finishes the missing steps without changing the images already
  published.
- **The staging instance is not set up yet** (repository variables missing, spec 005): the
  images and the release page are still published; the deployment step is skipped and the run
  says so.
- **A changelog section exists but is empty**: treated as missing (User Story 2, scenario 3).

## Requirements *(mandatory)*

Requirements use EARS notation. REQ-IDs have the form `REQ-RL-NNN` (RL = Release) and MUST be
referenced by commits, tests and pull requests (Principle I).

### Functional Requirements

**Starting a release**

- **REQ-RL-001**: When a tag of the form `vMAJOR.MINOR.PATCH` (three non-negative integers
  without leading zeros) is pushed, the CI system shall start a release run for that tag.
  Other tags shall not start a release run.
- **REQ-RL-002**: If the tagged commit is not on the main branch, then the release run shall
  fail with a reason that says releases are cut from main, and shall publish nothing.
- **REQ-RL-003**: If the changelog has no non-empty section for the tag's version, then the
  release run shall fail with a reason that names the missing section, and shall publish
  nothing.
- **REQ-RL-004**: If the backend or the frontend image built for the tagged commit does not exist
  in the registry, then the release run shall fail with a reason that says to deploy that
  commit to staging first, and shall publish nothing.
- **REQ-RL-005**: The release run shall run all checks of REQ-RL-002 to REQ-RL-004 before its
  first publishing step.
- **REQ-RL-006**: While one release run is in progress, the CI system shall not start a second
  release run; the second waits.

**Publishing**

- **REQ-RL-010**: When the checks have passed, the release run shall publish the backend and the
  frontend image built for the tagged commit under the tag's name as well, without building them
  again, so that the released image and the image of the commit are identical.
- **REQ-RL-011**: When the images are published, the release run shall create a release for the
  tag in the repository, whose title is the tag and whose text is the changelog section of that
  version.
- **REQ-RL-012**: If a release for the tag already exists, then the release run shall not change
  it or the images already published under the tag, and shall report that the version is
  already released.
- **REQ-RL-013**: The release images shall stay private packages of the repository, like the
  staging images (ADR-012).

**Deploying the release**

- **REQ-RL-020**: When the release is created, the release run shall deploy the tag's images to
  the staging instance through the existing deployment (REQ-DP-032 to REQ-DP-036), so that
  migrations are applied before the new version serves requests.
- **REQ-RL-021**: When the release has been deployed, the staging instance shall report the
  commit of the tag and the release's image name (REQ-DP-035).
- **REQ-RL-022**: While the staging instance is not set up (spec 005, quickstart S8 and S9), the
  release run shall skip the deployment, say so in the run, and still succeed.
- **REQ-RL-023**: A release deployment and a staging deployment shall never run at the same time
  (REQ-DP-034). Waiting for each other shall never prevent a commit's images from being built.
- **REQ-RL-024**: If `main` has moved past the tagged commit when the release run reaches the
  deployment, or while the deployment waits for another one (REQ-RL-023), then the release run
  shall skip the deployment, say so in the run, and still succeed, so that staging never goes
  back to an older version.
- **REQ-RL-025**: If `main` has moved past the commit of a deployment that a merge to `main`
  started, when that commit's images are built or while the deployment waits for another one
  (REQ-DP-034), then the deployment run shall skip the deployment, say so in the run, and still
  succeed, so that staging never goes back to an older commit. A deployment started by hand
  shall deploy the commit it is given.

**Keeping images**

- **REQ-RL-030**: When the staging clean-up runs, it shall keep every image version that carries
  a release tag, the version the run has just deployed, and the two newest other versions, of
  each image, and shall remove all other versions. This changes the retention of spec 005.
- **REQ-RL-031**: If the clean-up fails, then the deployment run shall fail (as in spec 005).
- **REQ-RL-032**: The deployment and release workflows shall use no action that runs on Node.js
  20 (issue #35).

**Changelog and documentation**

- **REQ-RL-040**: The repository shall contain a `CHANGELOG.md` in the "Keep a Changelog" 1.1.0
  format: an "Unreleased" section first, then one section per released version, newest first,
  each with its release date and only the groups that have entries (Added, Changed, Fixed,
  Removed, Security).
- **REQ-RL-041**: Every feature entry in the changelog shall name its spec and its REQ-ID range.
- **REQ-RL-042**: The v0.1.0 section shall list the features merged to main at the tagged commit,
  and nothing that is not.
- **REQ-RL-043**: The repository documentation shall state the versioning rule, the steps to cut
  a release, what the release run does, and how to recover from each failure of REQ-RL-002 to
  REQ-RL-004.
- **REQ-RL-044**: The CI system shall check on every pull request that the changelog keeps the
  format of REQ-RL-040 (an "Unreleased" section, versions in descending order, dated headings).

**Quality gates**

- **REQ-RL-050**: The tests for this feature shall run in CI with the existing gates (lint, type
  checks, boundary checks, coverage at or above 70%).

### Key Entities

- **Version**: `MAJOR.MINOR.PATCH`. Starts at `0.1.0`; while in development (`0.y.z`), a new
  minor version is cut for each milestone (M1 → 0.1.0, M2 → 0.2.0) and a patch version for
  fixes only.
- **Release**: One version published from one commit on main: the two images under the version
  tag, the release page with the changelog section, and its deployment to staging.
- **Changelog section**: The part of `CHANGELOG.md` for one version: heading with version and
  date, and entries grouped by kind, each naming its spec and REQ-ID range.
- **Image version**: One built backend or frontend image in the registry. It carries the commit
  tag (`sha-<commit>`), may carry `staging`, and carries a version tag once released.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: v0.1.0 is released and running on staging before the mid-term presentation on
  2026-12-16.
- **SC-002**: A release needs no manual step beyond editing the changelog and pushing one tag;
  from the tag push to the release running on staging takes under 10 minutes.
- **SC-003**: In tests, 100% of the wrong tags of User Story 2 fail before anything is published.
- **SC-004**: The released images are identical to the images of the tagged commit (same
  content identifier), checked in the release test.
- **SC-005**: After a release and two later merges, the released images still exist and the
  registry holds at most the released versions plus two other versions per image.
- **SC-006**: A team member who did not build this feature cuts a release (or a dry run) using
  only the documentation, without help.
- **SC-007**: Test coverage stays at or above 70%.

## Assumptions

- **One environment** (spec 005): the release runs on the staging instance; there is no
  production. The next merge to main replaces it there; the released images stay available.
- **Private images** (ADR-012): the images stay private packages. "Published" means available
  in the repository's registry to the team and to the staging instance, not public.
- **Quota**: each released version keeps about 0.4 GB of images (ADR-012 estimate). With one
  release per milestone, the 2 GB quota holds; the clean-up keeps the rest small.
- **No automatic version bumps or generated release notes**: a maintainer writes the changelog by
  hand. The changelog is the single source of the release text.
- **No image signing or software bill of materials** in this feature.
- **Course schedule**: v0.1.0 for the mid-term (M1, 2026-12-16), a later version for the final
  presentation (M2, 2027-02-03).
- **Spec 005 is updated in the same pull request**: its assumption "keeping the last two
  versions" points to REQ-RL-030.
- **Dependencies**: the staging deployment and its image build (spec 005, ADR-012), the GitHub
  Actions workflows and their action pins (issue #35), and the specs listed in v0.1.0 (001 to
  005, and what of 006 is merged at the tag).
