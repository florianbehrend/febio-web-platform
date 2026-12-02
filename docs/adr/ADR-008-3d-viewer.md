---
status: proposed
date: 2026-12-01
decision-makers: FEBio Web Platform team (5 members)
consulted: Claude Code (drafting agent)
informed: Course supervisors
---

# ADR-008: Show 3D geometry with three.js and binary glTF

## Context and Problem Statement

The parts in uploaded CAD files often have no meaningful names (the provided files call
them `Assembly`, `Assembly.2`, `Assembly.3`). Designers must be able to see the model,
rotate it and tell parts apart by selecting them (spec 003, REQ-SI-024 to REQ-SI-026).
Angular Material has no 3D component. Which library renders the model, and in which format
does the backend deliver it?

## Decision Drivers

1. Per-part picking and highlighting.
2. Open-source licence that allows commercial use.
3. Small addition to the bundle; works with Angular 22 standalone components.
4. A standard file format, so the backend needs no viewer-specific code.

## Considered Options

- three.js + binary glTF (`.glb`)
- Babylon.js + glTF
- `<model-viewer>` web component
- vtk.js

## Decision Outcome

Chosen option: **three.js** (MIT) with its `GLTFLoader` and `OrbitControls`, wrapped in one
Angular component. The backend writes one **binary glTF 2.0** file per geometry with one
mesh node per part, named with the part's body ID
([research R8, R9](../../specs/003-simulation-input-setup/research.md)).

### Consequences

- Good: de-facto standard library, large community, well known to coding agents; glTF is an
  open Khronos standard.
- Good: one node per part makes picking (raycaster) and highlighting (material swap) simple.
- Good: viewer colours are read from the Material theme tokens, so light/dark and the "no
  literal colours" rule of spec 002 keep working.
- Bad: unit tests run in jsdom without WebGL. GPU-free logic is kept in plain functions with
  unit tests; rendering and picking are tested end to end with Playwright in Chromium.
- Bad: three.js has no semantic versioning guarantees between releases; the version is
  pinned in `package-lock.json` and upgraded deliberately.
- This decision covers the geometry preview only. Showing simulation results (contour
  plots, animations) is decided in the results feature and may choose differently.

## Pros and Cons of the Other Options

- **Babylon.js** (Apache-2.0): equally capable, but a larger engine with more than this
  feature needs.
- **`<model-viewer>`** (Apache-2.0): very little code, but no per-part picking or
  highlighting.
- **vtk.js** (BSD-3): strong for scientific results and a candidate for the results
  feature; heavier and less direct for simple part picking.
