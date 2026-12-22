# Changelog

All notable changes to the FEBio web platform are recorded here. The format follows
[Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html) (`0.y.z` while the platform is in
development). Every feature entry names its spec in `specs/` and its REQ-ID range. How to cut
a release: [docs/releasing.md](docs/releasing.md).

## [Unreleased]

### Added

- Backend foundation: one-command local stack, background jobs with status, documented REST
  API under `/api/v1`, module boundaries checked in CI, structured JSON logs, configuration
  from environment variables only (spec 001, REQ-BF-001 to REQ-BF-080).
- Frontend foundation: light and dark theme that follows the system and can be chosen and kept,
  deep links that survive a reload, one consistent look on every screen, accessibility checks
  in CI (spec 002, REQ-FE-001 to REQ-FE-018).
- Simulation input setup: upload a STEP or IGES geometry and see its parts in 3D; material
  library with predefined and own materials and assignment to parts; fixations, prescribed
  movements and forces; contacts with friction; readiness report; duplicate a setup; mesh
  sizes per part; dismiss a failed upload (spec 003, REQ-SI-001 to REQ-SI-096 and REQ-SI-104
  to REQ-SI-106).
- User authentication: sign-in for every screen and API call, server-side sessions, sign-out
  and password change, accounts managed by the administrator on the server, slowed-down
  repeated failed sign-ins, logged security events (spec 004, REQ-AU-001 to REQ-AU-080).
- Staging deployment on one VM behind Caddy over HTTPS, deployed on every merge to main with
  migrations first, nightly backups with a tested restore, health monitoring, personal access
  for operators (spec 005, REQ-DP-001 to REQ-DP-071).
- Releases: a version tag publishes the tested images of that commit under the version,
  creates the GitHub release from this changelog and deploys it to staging; released images are
  kept by the image clean-up (spec 007, REQ-RL-001 to REQ-RL-050).

### Changed

- CI runs on Node.js 24 actions only (issue #35), cancels superseded runs of a pull request and
  reuses Docker layers in the end-to-end job (issue #33).

### Fixed

- A flaky Playwright test for selecting a part in the 3D preview (issue #28).
