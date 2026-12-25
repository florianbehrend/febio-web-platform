# Contract: UI screens (mesh generation)

**Feature**: [spec.md](../spec.md) | **Requirements**: REQ-ME-040…044, REQ-ME-063…065

Extends the Mesh step of spec 003
([ui-screens.md](../../003-simulation-input-setup/contracts/ui-screens.md)). No new route.

## Mesh step additions

Keep per-part `max_mesh_size_mm` editors. Below them:

1. **Mesh status** — chip/text: none / generating (with elapsed time) / ready / out of date /
   failed; out-of-date reason when present.
2. **Actions** (owner + `may_change` only):
   - Generate mesh — enabled when ready and not generating; otherwise explain + link to
     readiness (REQ-ME-063). If `geometry_analysis.state` is `pending`, say that analysis
     is not ready. If it is `failed`, show the stored analysis-failure reason; a new
     start retries the analysis (REQ-ME-016).
   - Delete mesh — when a mesh exists and not generating.
   - Dismiss failure — when `failure_detail` is set and not generating.
3. **Statistics** — totals and per-part table (counts, types, size used, quality min/mean,
   below-threshold count). Warn when any part has `quality_below_threshold > 0`
   (REQ-ME-032). Show that the mesh is a sector and its angle (REQ-ME-014).
4. **Mesh view** — toggle or tab in the shared 3D panel: geometry preview vs mesh edges.
   Hide/show parts; selection sync with part list (REQ-ME-041, REQ-ME-042). Banner when out
   of date (REQ-ME-043). If `preview_available` is false, show message instead of canvas
   (REQ-ME-044).

Non-owners see status, stats and view read-only; no generate/delete/dismiss (REQ-ME-060).

## Polling

While `state === generating`, or while `geometry_analysis.state === pending`, poll
setup/mesh every ~1 s (same pattern as geometry import); stop on terminal state or
destroy (REQ-ME-064).

## Accessibility (REQ-ME-065)

Theme tokens only; keyboard for all actions and part visibility; free orbit without keyboard
is OK if the part list remains the alternative for selection (spec 002).
