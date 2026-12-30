# Contract: Configuration and logs (running a simulation)

**Feature**: [spec.md](../spec.md) | **Plan**: [plan.md](../plan.md)

## Settings (`core.config.Settings`, `.env.example`)

| Variable | Default | Requirement | Notes |
|----------|---------|-------------|-------|
| `SIMULATION_SECTOR_MAX_RUNTIME_SECONDS` | 3600 | REQ-RN-038, REQ-RN-059 | Per attempt; capped by the solver job type's ceiling (REQ-SR-040) |
| `SIMULATION_FULL3D_MAX_RUNTIME_SECONDS` | 21600 | REQ-RN-038, REQ-RN-059 | Named in the full 3D warning (REQ-RN-023) |
| `SIMULATION_CHECK_MAX_RUNTIME_SECONDS` | 120 | research R4 | The pre-start check job |
| `SIMULATION_FULL3D_ENABLED` | `false` | REQ-RN-016, REQ-RN-059 | Off: a full 3D mesh is refused in the check; on: the full 3D warning and limit apply |

All four are also listed in the project-wide `contracts/configuration-and-logs.md`.

## Log events (structlog, `snake_case`, REQ-RN-058)

| Event | Fields |
|-------|--------|
| `run_check_started` / `run_check_finished` | `setup_id`, `account_id`, `model_kind`, `sharp_corners`, `refusal` |
| `run_started` | `setup_id`, `run_id`, `account_id`, `model_kind`, `settings_origin` |
| `run_refused` | `setup_id`, `account_id`, `reason_code` |
| `run_attempt_started` | `run_id`, `attempt`, `settings` |
| `run_attempt_ended` | `run_id`, `setup_id`, `attempt`, `model_kind`, `outcome`, `travel_reached_mm`, `run_time_s`, `time_steps`, `nodes`, `elements`, `contact_pairs`, `max_penetration_mm`, `files_bytes`, `reason` |
| `run_retry_submitted` | `setup_id`, `run_id`, `attempt`, `model_kind`, `settings_origin`, `travel_reached_mm`, `reason` (of the attempt that ended early) |
| `run_retry_not_submitted` | `run_id` (error level; the queue refused the retry, the run ends with the attempt that ended early) |
| `run_attempt_not_recorded` | `run_id`, `attempt` (error level; recording `platform_error` failed too, REQ-RN-039; the job still fails with its code) |
| `run_attempt_repeated` | `run_id`, `attempt`, `repeat_of` (after `worker_lost`, REQ-RN-048) |
| `run_cancelled` | `run_id`, `account_id` |
| `run_deleted` | `run_id`, `account_id` |

Never logged: geometry, mesh or solver input content, snapshot content, output file content.
