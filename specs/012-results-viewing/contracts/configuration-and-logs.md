# Contract: Configuration and logs (viewing results)

**Feature**: [spec.md](../spec.md) | **Plan**: [plan.md](../plan.md)

## New settings

Added to `core.config.Settings`, `.env.example` and the table of spec 001's
configuration-and-logs contract (REQ-RS-008, research R15).

| Variable | Required | Default | Secret | Used by | Meaning |
|----------|----------|---------|--------|---------|---------|
| `RESULTS_MAX_STEP_VALUES_BYTES` | no | `67108864` (64 MiB) | no | worker | Largest total size of the per-step output files (log and rigid body data) that a reading accepts. Above it the result is "not available" |
| `RESULTS_MAX_STATES_BYTES` | no | `2147483648` (2 GiB) | no | api | Largest plot file the 3D view reads (from PR 5). Above it the run has no 3D result; the curve stays |
| `RESULTS_READING_MAX_WAIT_SECONDS` | no | `1800` | no | worker | How long a reading may wait in the queue before it counts as lost (research R7) |

All must be positive integers; `Settings` refuses anything else at start-up.

## Log events

| Event | Level | Fields | When |
|-------|-------|--------|------|
| `result_read` | info (warning for `not_available`) | `run_id`, `trigger` (`run_final`, `sweep`, `read_again`), `outcome` (`available`, `not_available`, `no_result`, `stored_nothing`), `reason_code`, `duration_ms`, `rules_version` | Every reading (REQ-RS-103) |
| `result_read_requested` | info | `run_id`, `setup_id`, `account_id`, `started` (boolean) | "Read again" (REQ-RS-009) |
| `result_reading_lost` | warning | `run_id`, `job_id`, `cause` (`job_ended`, `job_unknown`, `waited_too_long`) | `read_missing` clears a token whose job ended without storing, is unknown, or waited too long in the queue |
| `result_callback_failed` | error | `run_id`, `error_type` | A callback of `on_run_final` raised (no message text, it may hold a path) |

Never logged: contents of output files, user texts (setup, part names), paths outside
`STORAGE_DIR`, full request bodies.
