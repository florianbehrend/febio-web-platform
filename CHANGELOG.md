# Changelog

All notable changes to the FEBio web platform are recorded here. The format follows
[Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html) (`0.y.z` while the platform is in
development). Every feature entry names its spec in `specs/` and its REQ-ID range. How to cut
a release: [docs/releasing.md](docs/releasing.md).

## [Unreleased]

### Added

- Version check: a change of a setup or material that someone else, or another tab, has changed
  in the meantime is refused instead of overwriting that change; the screens say who changed it
  and when, and keep what was typed (spec 011, REQ-GR-050 to REQ-GR-055, REQ-GR-074,
  REQ-GR-075, REQ-GR-083).
- History of a setup: who changed which input, when, and its old and new value, including
  uploads and imports of a geometry; "Show what changed" after a refused save lists what others
  changed in the meantime (spec 014, REQ-CH-001 to REQ-CH-017, REQ-CH-030, REQ-CH-040 to
  REQ-CH-045, REQ-CH-070 to REQ-CH-077).
- History of a user material: who changed its name, model, density, parameters or hardness, when,
  and the old and new value; "Show what changed" after a refused save (spec 014, REQ-CH-007,
  REQ-CH-011, REQ-CH-030, REQ-CH-044, REQ-CH-070, REQ-CH-074).

### Changed

- API: changing or deleting an existing setup or material needs its version in `If-Match`
  (428 without it, 412 for an old one); answers state it as `ETag` and `version` (spec 011,
  REQ-GR-050 to REQ-GR-053).
- API: a request that sends the values a setup or material already has raises no version
  (REQ-GR-051, REQ-CH-006); a 412 answer states `changes_since` (REQ-CH-045).

## [0.1.0] - 2026-12-23

### Added

- Backend foundation: one-command local stack, background jobs with status, documented REST
  API under `/api/v1`, module boundaries checked in CI, structured JSON logs, configuration
  from environment variables only (spec 001, REQ-BF-001 to REQ-BF-080).
- Frontend foundation: light and dark theme that follows the system and can be chosen and kept,
  deep links that survive a reload, one consistent look on every screen, accessibility checks
  in CI, support for the latest two versions of Chrome, Edge, Firefox and Safari (spec 002,
  REQ-FE-001 to REQ-FE-020).
- Simulation input setup: upload a STEP or IGES geometry and see its parts in 3D; material
  library with predefined and own materials (linear elastic, Neo-Hooke, Mooney-Rivlin and
  Yeoh, with warnings for unusual Yeoh values) and assignment to parts; fixations, prescribed
  movements and forces; contacts with friction; mesh sizes per part, not below 0.01 mm;
  readiness report that leads to what is missing and warns about parts smaller than the
  smallest mesh size; Back and Next between the steps; duplicate a setup; dismiss a failed
  upload (spec 003, REQ-SI-001 to REQ-SI-109).
- User authentication: sign-in for every screen and API call, server-side sessions, sign-out
  and password change, accounts managed by the administrator on the server, slowed-down
  repeated failed sign-ins, logged security events (spec 004, REQ-AU-001 to REQ-AU-080).
- Staging deployment on one VM behind Caddy over HTTPS, deployed on every merge to main with
  migrations first, nightly backups with a tested restore, health monitoring, personal access
  for operators (spec 005, REQ-DP-001 to REQ-DP-071).
- Resource ownership: setups and the materials users create have an owner, and only the owner
  can change or delete them; everyone signed in can see and copy them; the administrator can
  transfer them to another owner on the server (spec 006, REQ-OW-001 to REQ-OW-062).
- Design language: one set of colours, surfaces and controls for every screen in both themes
  (spec 007-design-language, REQ-DL-001 to REQ-DL-022).
- Releases: a version tag publishes the tested images of that commit under the version,
  creates the GitHub release from this changelog and deploys it to staging; released images are
  kept by the image clean-up (spec 007-release, REQ-RL-001 to REQ-RL-050).

### Changed

- CI runs on Node.js 24 actions only (issue #35), cancels superseded runs of a pull request and
  reuses Docker layers in the end-to-end job (issue #33).

### Fixed

- A flaky Playwright test for selecting a part in the 3D preview (issue #28).
