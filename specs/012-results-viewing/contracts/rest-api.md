# REST API: Viewing Results

**Feature**: [spec.md](../spec.md) | **Plan**: [plan.md](../plan.md)

All paths are under `/api/v1`, added with `identity.include_protected` (a client that is not
signed in gets 401 as in spec 004, REQ-RS-101), and errors are Problem Details
(REQ-BF-005). `backend/openapi.json` and `frontend/src/app/core/api/schema.d.ts` are
regenerated in each PR that changes an operation (REQ-RS-100).

## Operations

| Operation | Method and path | PR | Requirements |
|-----------|-----------------|----|--------------|
| `getRunResult` | `GET /setups/{setupId}/runs/{runId}/result` | 1 | REQ-RS-002, 020 to 042, 100, 101 |
| `readRunResultAgain` | `POST /setups/{setupId}/runs/{runId}/result/read` | 1 | REQ-RS-009, 102 |
| `exportRunCurve` | `GET /setups/{setupId}/runs/{runId}/result/curve.csv?part={partId}` | 2 | REQ-RS-070, 073 to 075 |
| `compareRuns` | `GET /comparisons?runs={runId}[:{partId}],…` | 3 | REQ-RS-060 to 069 |
| `exportComparison` | `GET /comparisons/curves.csv?runs=…` | 3 | REQ-RS-071, 073 to 075 |
| `exportRunReport` | `GET /setups/{setupId}/runs/{runId}/result/report.html` | 4 | REQ-RS-072 to 075 |
| `listRunStates` | `GET /setups/{setupId}/runs/{runId}/result/states` | 5 | REQ-RS-090, 091, 093 |
| `getRunState` | `GET /setups/{setupId}/runs/{runId}/result/states/{index}?field=` | 5 | REQ-RS-090 to 092, 095 |

Access (REQ-RS-101): every operation first finds the run with `simulation.get_run`; a setup
or run that does not exist or that the viewer may not see is 404, as for the run operations
of spec 010. Only `readRunResultAgain` changes anything; it checks the owner after "not
found" (REQ-OW-023) and refuses other users with 403 as in REQ-OW-021. It is a write under
`/setups/{setupId}/runs/{runId}`, so it gets an entry in `backend/tests/ownership_requests.py`
(REQ-RS-102, REQ-OW-061). It does not read `If-Match`: like the run operations of spec 010 it
does not change the setup's inputs (spec 011 REQ-GR-054).

## `getRunResult` → 200

```json
{
  "run_id": "…", "setup_id": "…", "setup_name": "O-ring 0.05",
  "started_at": "2026-12-20T10:15:00Z",
  "state": "available",
  "reason_code": null, "reason": null,
  "reading_again": false,
  "can_read_again": true,
  "last_failure": null,
  "read_at": "2026-12-20T10:31:12Z", "rules_version": 1,
  "model": {"kind": "sector", "sector_angle_deg": 5.0, "force_scale": 72.0,
            "statement": "Force of the full ring, computed on a 5° sector."},
  "marks": [{"code": "settings_changed", "text": "Settings changed, not validated: …"}],
  "validated": false,
  "incomplete": false,
  "setup_changed_since": false,
  "no_curve_reason": null,
  "curves": [
    {"part_id": "…", "part_name": "Housing", "unit_travel": "mm", "unit_force": "N",
     "total_travel_mm": 4.0, "travel_reached_mm": 4.0, "complete": true,
     "points": [[0.0, 0.0213], [0.05, 0.0417]],
     "key_values": {"peak_force_n": 3.91, "travel_at_peak_mm": 2.45,
                    "force_at_end_n": 0.63, "rising_at_end": false}}
  ],
  "has_3d": null
}
```

- `state`: `being_read` | `available` | `not_available` | `no_result` (REQ-RS-002). With
  `no_result`, `reason_code` is `not_ended`, `cancelled`, `no_converged_step` or
  `before_feature`; with `not_available` one of the codes of data-model.md. `reason` is the
  plain text; for `cancelled` and `no_converged_step` it is the run's reason, or the stored
  one where only the reading found that no step converged (REQ-RS-055).
- `curves` and `key_values` are present only for `available`. Numbers are the stored floats,
  not rounded (REQ-RS-033). Incomplete key values: `highest_force_n`,
  `travel_at_highest_mm`, `travel_reached_mm`, `total_travel_mm` (REQ-RS-032).
- `reading_again` is true while an `available` result is read again; `last_failure`
  (`{"at", "reason_code", "reason"}`) names a later reading that failed (REQ-RS-009).
- `can_read_again` (boolean) says whether `readRunResultAgain` would start a reading for this
  viewer now: true only for a user who may change the setup, where the state allows it
  (data-model.md, validation rules), and no reading is in progress (no token is set). It is
  therefore true for `being_read` as long as no reading was started for the run, and false
  from the start of a reading until it has ended (REQ-RS-009).
- `setup_name` is the setup's current name; the run's snapshot part names are used for parts.

## `readRunResultAgain` → 202

Body: none. Answer: the `getRunResult` body after the request. 202 and no second reading
while a reading is in progress (a token is set). An eligible run without a row yet is started
(research R6). 503 when the queue is unavailable; nothing is
changed then. 409 Problem Details with `reason_code` for a run that cannot
be read (`not_ended`, `cancelled`, `no_converged_step`).

## `exportRunCurve` → 200 `text/csv; charset=utf-8`

`Content-Disposition: attachment; filename="result-<run start, UTC, yyyymmdd-hhmm>.csv"` (no
user text in the file name). Layout (research R10):

```text
Setup,O-ring 0.05
Run started,2026-12-20T10:15:00Z
Driven part,Housing
Model,"Force of the full ring, computed on a 5° sector."
Marks,"Settings changed, not validated: …"
State,complete
Peak force (N),3.91
Travel at peak (mm),2.45
Force at end (N),0.63
Reading rules,1

Travel (mm),Mounting force (N)
0.0,0.0213
0.05,0.0417
```

For an incomplete run the state row is `incomplete` and the key-value rows are `Highest force
reached (N)`, `Travel at highest force (mm)`, `Travel reached (mm)` with "2.9 of 4.0"
(REQ-RS-074). 409 if the result is not `available`; 404 for an unknown `part`.

## `compareRuns` → 200

Query `runs`: comma-separated `runId` or `runId:partId`, 1 to 4 distinct runs in order. More
than 4 distinct runs → 400 "A comparison holds at most four runs." (no run named,
REQ-RS-061). A run named twice counts once, at its first place.

```json
{
  "runs": [
    {"run_id": "…", "state": "shown", "setup_name": "O-ring", "started_at": "…",
     "part_id": "…", "part_name": "Housing", "driven_parts": [{"part_id": "…", "body_id": "…", "name": "Housing"}],
     "model": {…}, "marks": […], "incomplete": false, "curve": {…}},
    {"run_id": "…", "state": "no_curve", "result_state": "being_read"},
    {"state": "gone"}
  ],
  "reference_run_id": "…",
  "message": null,
  "key_values": [
    {"run_id": "…", "values": {…},
     "difference": {"peak_force_n": 1.29, "peak_force_percent": 33.2,
                    "travel_at_peak_mm": 0.19, "force_at_end_n": 1.62,
                    "force_at_end_percent": 265.6},
     "no_difference_reason": null}
  ],
  "inputs": {
    "geometry": "same",
    "differences": [
      {"field": "contact.friction", "subject": ["Seating", "O-ring"],
       "values": [0.01, 0.05]}
    ]
  }
}
```

- `state` per run: `shown`, `no_curve` (with `result_state`, REQ-RS-067), `gone` (no other
  member: the same for a deleted run and one the viewer may not see).
- `reference_run_id`: the first run with a curve; `message` says "A comparison needs two
  runs." when only one curve is left (REQ-RS-067).
- `difference` is null with `no_difference_reason: "incomplete"` where either run of the pair
  is incomplete (REQ-RS-064); `*_percent` is omitted where the reference force is ≤ 0
  (REQ-RS-063).
- `inputs.geometry`: `same` or `different`; with `different`, `differences` lists only the
  model and the settings (REQ-RS-065). Parts and contacts are named by the reference run's
  names; `only_in` lists runs where a part has no partner.
- Part choice (REQ-RS-069): `runId:partId` names it; without it, the first driven part in part
  order. Where the runs share a geometry, the client sends the paired part ids, which it
  takes from `driven_parts[].body_id` (also in the answer).

## `exportComparison` → 200 `text/csv`

The metadata block once per run, prefixed by `Run 1`, `Run 2`, …, then one table with the
columns `Run`, `Travel (mm)`, `Mounting force (N)` (REQ-RS-071). Runs that are not `shown`
are named in the metadata with their state and have no rows.

## `exportRunReport` → 200 `text/html` (PR 4)

`Content-Disposition: attachment`, `Content-Security-Policy: default-src 'none'; style-src
'unsafe-inline'`. One self-contained page (research R10).

## `listRunStates`, `getRunState` (PR 5)

`listRunStates` → `{"available": true, "reason": null, "states": [{"index": 0, "travel_mm":
0.0}, …]}`. `getRunState` with `field` = `contact_pressure` | `von_mises`, or the nearest
state to `travel_mm=` → `{"index", "travel_mm", "field", "unit": "MPa", "min", "max",
"parts": [{"part_id", "positions": "<base64 float32>", "values": "<base64 float32>"}]}`. The
exact layout is fixed in PR 5 (research R12).
