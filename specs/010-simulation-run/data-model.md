# Data Model: Running a Simulation

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Date**: 2026-12-18

Owned by `febio_platform.simulation`. Runs reference a setup but keep everything they use in
their own storage (REQ-RN-030), so changes to the setup or its mesh never change a run.

```text
setup 1──* simulation_run 1──1..2 simulation_attempt ──1 jobs.job (simulation_attempt)
                 │  └── rerun_of → simulation_run (changed settings, REQ-RN-045)
setup 1──0..1 simulation_check ──1 jobs.job (simulation_check)
```

## simulation_run

| Field | Type | Null | Notes |
|-------|------|------|-------|
| `id` | UUID | no | PK |
| `setup_id` | UUID | no | FK → `setup.id` ON DELETE CASCADE (REQ-RN-035) |
| `started_by` | UUID | no | Account (REQ-RN-058) |
| `started_at` | timestamptz | no | |
| `fingerprint` | char(64) | no | SHA-256 of snapshot + mesh fingerprint + settings (research R6) |
| `snapshot_fingerprint` | char(64) | no | SHA-256 of snapshot + mesh fingerprint only; for "changed since" (REQ-RN-033) |
| `model_kind` | text | no | `sector` \| `full3d` |
| `sector_angle_deg` | double | yes | When `sector` |
| `has_tetrahedra` | boolean | no | REQ-RN-014 |
| `settings_origin` | text | no | `default` \| `sharp_corner` \| `user` |
| `settings` | jsonb | no | Settings of the first attempt (research R10) |
| `marks` | jsonb | no | List of mark codes with text (REQ-RN-063): `full3d`, `tetrahedra`, `deformable_contact`, `settings_changed`, `settings_changed_by_user`, `incomplete` |
| `rerun_of` | UUID | yes | FK → `simulation_run.id` ON DELETE SET NULL |
| `cancel_requested_at` | timestamptz | yes | |
| `ended_at` | timestamptz | yes | Set when the last attempt ends or the run is cancelled |
| `storage_key` | text | no | `runs/{id}` under `STORAGE_DIR` |

Index on (`setup_id`, `fingerprint`) and on (`setup_id`, `started_at desc`). No unique index:
duplicates are refused in the start service, under the setup row lock (REQ-RN-037), by
looking for a run with the same fingerprint whose derived state is waiting, running,
retrying or finished (REQ-RN-024). Two runs that were both started before the rule applied
can therefore both finish without a database error.

## simulation_attempt

| Field | Type | Null | Notes |
|-------|------|------|-------|
| `id` | UUID | no | PK |
| `run_id` | UUID | no | FK CASCADE |
| `number` | smallint | no | 1, 2, …; unique with `run_id` |
| `kind` | text | no | `first` \| `retry` (REQ-RN-040) \| `repeat` (after `worker_lost`, REQ-RN-048) |
| `repeat_of` | UUID | yes | Attempt this one repeats; at most one repeat per attempt |
| `job_id` | UUID | no | Job of type `simulation_attempt` |
| `settings` | jsonb | no | Settings used (research R10) |
| `outcome` | text | yes | `normal` \| `ended_early` \| `solver_stalled` \| `timeout` \| `solver_killed` \| `worker_lost` \| `cancelled` \| `prepare_failed` \| `platform_error` (REQ-RN-039, migration 0018); null while active. System-set codes are copied from the job record by `recover_lost_attempts` or when read |
| `reason` | text | yes | Readable reason when not `normal` |
| `travel_reached_mm` | double | yes | Last converged travel |
| `total_travel_mm` | double | yes | Null for force-only setups |
| `sim_time_reached` | double | yes | |
| `total_time_s` | double | yes | Model time of the attempt, for the incomplete mark when there is no travel (migration 0018) |
| `run_time_s` | double | yes | |
| `nodes`, `elements`, `contact_pairs`, `time_steps` | integer | yes | REQ-RN-062 |
| `max_penetration_mm` | double | yes | Research R9 |
| `log_excerpt` | text | yes | At most 100 lines (REQ-SR-014) |
| `files_bytes` | bigint | yes | Total size of the attempt's files (REQ-RN-062) |
| `force_scale` | double | yes | 360 / sector angle, 1 for full 3D (REQ-RN-005, REQ-RN-066) |
| `step2_start_time` | double | yes | Simulation time at which step 2 begins (REQ-RN-066, research R8); null for an attempt that was not prepared |
| `reaction_files` | jsonb | yes | `{part_id: file name}` of the reaction force files, as `write_model` returns them (`WrittenModel.reaction_files`); null until the input is written. Lets the output be read again without building the model again (spec 012 REQ-RS-009) |
| `automatic_changes` | jsonb | no | e.g. `[{"code":"corners_rounded","radius_mm":0.1}]` |
| `started_at`, `ended_at` | timestamptz | yes | |

## simulation_check

| Field | Type | Null | Notes |
|-------|------|------|-------|
| `setup_id` | UUID | no | PK, FK CASCADE; one current check per setup |
| `job_id` | UUID | no | |
| `snapshot_fingerprint` | char(64) | no | Inputs the check was computed for |
| `result` | jsonb | yes | `{kind, readiness_warnings[], sharp_corners[{part_id, r, z, angle_deg}], full3d_overlaps[{part_a, part_b}], refusal}` |
| `created_at` | timestamptz | no | |

A check is **current** when its `snapshot_fingerprint` equals the setup's current one.

## Derived run state (REQ-RN-031, research R7)

| State | When |
|-------|------|
| `cancelled` | `cancel_requested_at` set, unless the last attempt's `outcome = normal` (REQ-RN-034) |
| `waiting` | Attempt 1's job is queued |
| `running` | Attempt 1's job is running |
| `retrying` | A `retry` attempt (or a `repeat` of it) is queued or running |
| `finished` | Last attempt `outcome = normal` |
| `incomplete` | Last attempt ended without `normal`, and some attempt has `travel_reached_mm > 0` (or `sim_time_reached > 0`) |
| `failed` | Last attempt ended without `normal`, and no attempt converged a step; or its job failed before the solver started |

An attempt whose job failed with the time-limit code gets `outcome = timeout`,
`reason = "time limit reached"` when the run is read; a lost worker gives
`outcome = worker_lost` with a reason that says the solver worker was stopped and the run can
be started again (REQ-RN-048). A job that failed as `job_error` without a recorded outcome
gets `platform_error` (REQ-RN-039); the job's message is not copied into the reason.
`prepare_failed` stays only where the handler recorded it. A lost attempt without its repeat
yet keeps the run running or retrying; a lost repeat ends it. Only `ended_early` and
`solver_stalled` after default settings lead to the retry (REQ-RN-040).

Reading a run copies a system-set outcome into the attempt and, when that outcome ends the
run, sets `simulation_run.ended_at` if it is still empty. A `worker_lost` attempt that is
waiting for its repeat does not end the run, and neither does `ended_early` or
`solver_stalled` of a default first attempt that is waiting for its retry (REQ-RN-040).
The read therefore writes; that is intended (research R7).

The `incomplete` mark (REQ-RN-047) describes the last attempt: its travel reached and its
reason, since the run shows that attempt's settings and output. Where the setup has no
travel, the mark uses the share of simulation time (`sim_time_reached` / `total_time_s`).

The solver gets the job's maximum run time less the time already used and a margin of 60 s
(`FINISH_MARGIN_SECONDS`), so that the adapter's own time limit (`timeout`) ends the solve
and the handler keeps the output and ends the run before the job's limit fires
(REQ-RN-038). Should the job's limit fire anyway, or another error leave the solve, the
handler collects what the solver wrote, records `platform_error` and raises again; when the
run is read, the job's `timeout` code wins over it (REQ-RN-039).

## Files on disk

```text
{STORAGE_DIR}/runs/{run_id}/
  snapshot.json                 # SetupSnapshot (research R6)
  mesh_info.json                # MeshInfo of the copy: kind, angle, axis, cut planes, fingerprint
  mesh/                         # copy from spec 009's mesh folder, unchanged format
  attempt-1/
    model/                      # written by the solver adapter (.feb lives here)
    output/                     # solver output files (REQ-SR-014)
  attempt-2/ …
```

Deleting a run removes its folder; deleting a setup removes its runs' folders after the
database rows are gone (same pattern as `geometry.remove_orphan_files`).

## Validation rules

- Settings fields (REQ-RN-044): `corner_radius_mm` 0 to 0.5, `contact_penalty` 10 to 1000,
  `max_step_mm` 0.005 to 0.1; refused with Problem Details naming the limit.
- A start without `confirmed: true`, or without a current check, is refused (409,
  REQ-RN-027).
- A rerun is allowed from a run in state `incomplete` or `failed`, whatever settings its last
  attempt used, except when the last attempt's outcome is `prepare_failed` (REQ-RN-043,
  REQ-RN-046). `can_change_settings` in the API is derived from this one rule.
