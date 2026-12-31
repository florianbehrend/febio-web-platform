# Data Model: Viewing Results

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Date**: 2026-12-30

Owned by `febio_platform.results`. A result belongs to exactly one run of spec 010 and is
deleted with it (REQ-RS-010). The run, its attempts, snapshot and files are read, never
changed.

```text
simulation_run 1──0..1 run_result ──0..1 jobs.job (result_read, while reading)
```

## run_result

| Field | Type | Null | Notes |
|-------|------|------|-------|
| `run_id` | UUID | no | PK, FK → `simulation_run.id` ON DELETE CASCADE (REQ-RS-010) |
| `state` | text | no | `reading` \| `available` \| `not_available` \| `no_result` \| `before_feature` (check constraint) |
| `reading_token` | UUID | yes | Made by the start of a reading, under the setup lock, and passed in the job's params (research R7) |
| `reading_job_id` | UUID | yes | Id that `submit_job` returned; only for `jobs.get_job` in `read_missing()`. Set and cleared with `reading_token` |
| `reading_started_at` | timestamptz | yes | When the reading was started; with `reading_token` |
| `trigger` | text | yes | `run_final` \| `sweep` \| `read_again` of the reading in progress |
| `rules_version` | smallint | yes | Reading rules that produced the stored result (REQ-RS-006, research R13) |
| `read_at` | timestamptz | yes | When the stored result was read |
| `read_ms` | integer | yes | How long it took (REQ-RS-103) |
| `attempt_number` | smallint | yes | The attempt the result was read from: the last one (REQ-RS-001) |
| `curves` | jsonb | yes | List of curves, below; `[]` for a run driven by forces only |
| `no_curve_reason` | text | yes | `no_driven_part` (REQ-RS-024) |
| `reason_code` | text | yes | Why `not_available`: `output_missing`, `output_truncated`, `output_malformed`, `step_values_too_large`, `reading_lost`. For `no_result`: `no_converged_step` |
| `reason` | text | yes | Plain text for `reason_code` |
| `failed_at` | timestamptz | yes | Last reading that failed while an earlier result stays `available` (REQ-RS-009) |
| `failed_code`, `failed_reason` | text | yes | Its reason |
| `states_available` | boolean | yes | 3D data present and within the limit (PR 5; null before) |
| `states_reason` | text | yes | Why there is no 3D result (REQ-RS-093) |

Rules:

- `state = available` ⇔ `curves`, `rules_version` and `read_at` are not null (check
  constraint).
- `state` is `not_available` or `no_result` ⇔ `reason_code` is not null; `curves` is then null.
  `no_result` ⇔ `reason_code = no_converged_step` (check constraints).
- `reading_token`, `reading_job_id` and `reading_started_at` are all set or all null, and
  `state = reading` ⇒ they are set (check constraints).
- `state = no_result`: the reading found no converged step after `t₂` in the files, although
  the metadata made the run eligible (REQ-RS-055, research R7).
- `state = reading` only before the first reading of the run has ended; a reading again of an
  `available`, `not_available` or `before_feature` row keeps its state and only sets the token
  (REQ-RS-009); the API reports the last two as `being_read` meanwhile (REQ-RS-002).
  A reading again that fails on an `available` row sets `failed_*` and keeps
  `curves`; one that succeeds clears `failed_*`.
- The migration inserts `before_feature` for every run whose derived state is final when it
  runs (research R6).

### curves (jsonb)

One object per driven part, in part order of the snapshot (REQ-RS-057):

```json
{
  "part_id": "…", "part_name": "Housing",
  "direction": [0.0, 0.0, -1.0],
  "total_travel_mm": 4.0, "travel_reached_mm": 4.0, "complete": true,
  "model": "sector", "sector_angle_deg": 5.0, "force_scale": 72.0,
  "points": [[0.0, 0.0213], [0.05, 0.0417], …],
  "key_values": {
    "peak_force_n": 3.91, "travel_at_peak_mm": 2.45, "force_at_end_n": 0.63,
    "rising_at_end": false
  }
}
```

For an incomplete run `key_values` is
`{"highest_force_n", "travel_at_highest_mm", "travel_reached_mm", "total_travel_mm"}`
and has no peak and no end force (REQ-RS-032). The part name is the one of the snapshot; the
setup's current name is read when the result is served.

## Derived API state

See research R7. The API state is one of `being_read`, `available`, `not_available`,
`no_result` (REQ-RS-002), computed from the run (`simulation.run_output`) and the row by one
pure function `result_state(run, row)`, used by every operation.

## What `results` reads from spec 010

Through `simulation.run_output(run_id)` ([contracts/module-interfaces.md](contracts/module-interfaces.md)):
the run's derived state, whether it was cancelled, its last attempt (number, output folder,
`force_scale`, `step2_start_time`, `reaction_files`, `travel_reached_mm`, `total_travel_mm`,
`sim_time_reached`), the model (`model_kind`, `sector_angle_deg`, axis of the mesh copy), the
marks, the settings, the snapshot, `setup_id`, `started_at`, `started_by`, and whether the
setup changed since (REQ-RN-033). `step2_start_time` and `reaction_files` are new per
attempt (research R3).

## Files

None in PRs 1 to 4: the result lives in the row, the output files stay those of spec 010
(`{STORAGE_DIR}/runs/{run_id}/attempt-n/output/`). The 3D view (PR 5) reads the plot file on
request and keeps nothing.

## Validation rules

- Comparison address: 1 to 4 distinct run ids, each optionally `:partId`; more than 4
  distinct runs → 400, reason names no run (REQ-RS-061); a malformed id → 400.
- Curve export: `part` must be a driven part of the run's result, else 404 with the part
  named as unknown.
- Read again: starts a reading where the API state is `available`, `not_available`,
  `no_result` with reason `before_feature`, or `being_read` for an eligible run that has no
  row yet (research R6). Only where a token is set does it answer 202 with the current state
  and start nothing. For every other `no_result` it answers 409 with the reason (REQ-RS-009,
  REQ-RS-055).
- `read_missing()` clears a token whose job is final without having stored, is unknown, or has
  waited in the queue for longer than `RESULTS_READING_MAX_WAIT_SECONDS`, whatever the
  run's age (research R7).
