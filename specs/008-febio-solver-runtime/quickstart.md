# Quickstart: FEBio Solver Runtime

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

How to check that the feature works, locally and on staging. Contracts:
[solver-adapter.md](contracts/solver-adapter.md), [jobs-module.md](contracts/jobs-module.md),
[operations.md](contracts/operations.md).

## Prerequisites

- Docker with Compose 2.24 or later; `.env` copied from `.env.example`
  (`DUMMY_JOBS_ENABLED=true`).
- A signed-in account is not needed: the checks below use `/health` and the smoke CLI.
- The first build compiles FEBio (a few minutes; later builds take it from the layer cache).

## L1. Start the stack and see the solver worker (US1 scenario 5, US5, SC-005)

```bash
docker compose up -d --build --wait
curl -s localhost:8000/api/v1/health | jq .components.solver_worker
docker compose ps solver-worker
```

Expected: `{"status": "ok", "workers": 1, "version": "4.13.0"}`; `solver-worker` is `healthy`.
`docker compose exec solver-worker cat /opt/febio/LICENSE` prints the MIT licence (REQ-SR-003).

## L2. Run the smoke model (US2, SC-006)

```bash
docker compose exec api python -m febio_platform.app.solver_smoke
```

Expected: exit code 0 and JSON with `reaction_force_n` ≈ 0.0248, `deviation` below 0.005,
`solver_version` 4.13.0. Within 2 minutes (SC-001).

## L3. A run past its limit leaves nothing behind (US3 scenario 1, SC-002)

```bash
docker compose exec api python -m febio_platform.app.solver_smoke --time-steps 1000000 --max-runtime 10
docker compose top solver-worker | grep -c febio4      # expect 0
```

Expected: the CLI reports the job `failed` with code `timeout`; no `febio4` process.

## L4. The pool process dies mid-run (REQ-SR-036)

Start a long run (`--time-steps 1000000`, no `--max-runtime`) in one terminal. In another:

```bash
docker compose exec solver-worker pkill -9 -f ForkPoolWorker
sleep 60; docker compose top solver-worker | grep -c febio4   # expect 0
```

Expected: the job ends `failed` with `worker_lost`; no `febio4` remains; the next smoke run
succeeds alone.

## L5. Imports do not wait behind a simulation (US4, SC-003)

Start a long run as in L4. Upload a geometry file in the web app (or submit a dummy job):
it starts within 10 seconds. Submit a second smoke run: it stays `queued` until the first ends.

## L6. Solver worker down (US5 scenario 2)

```bash
docker compose stop solver-worker
curl -s -o /dev/null -w '%{http_code}\n' localhost:8000/api/v1/health   # 200
curl -s localhost:8000/api/v1/health | jq .components.solver_worker      # unavailable
docker compose start solver-worker
```

## L7. Automated tests

```bash
cd backend
uv run pytest tests/unit tests/contract          # fake solver; prctl/proc tests run on Linux only
uv run pytest -m integration                      # DATABASE_URL, BROKER_URL
uv run pytest -m e2e tests/e2e/test_solver_runtime.py   # needs the stack from L1
```

## S1. On staging after the first deployment (SC-003, SC-004, R12)

Run by a team member with VM access (spec 005 quickstart, OS Login):

1. `/health` on the public address shows `solver_worker` ok with version 4.13.0.
2. Copy a generated #21 O-ring model directory to `/data/runs/measure/` in `solver-worker` and
   run FEBio there directly, once with each thread count, under the service's `cpus: 1.5`:

   ```bash
   docker compose exec -w /data/runs/measure -e LD_LIBRARY_PATH=/opt/febio/lib \
     -e OMP_NUM_THREADS=1 -e OMP_WAIT_POLICY=passive \
     solver-worker febio4 -i oring.feb      # then OMP_NUM_THREADS=2
   docker stats --no-stream solver-worker   # peak memory, in a second terminal
   ```

   Record run time and peak memory in research R12, set the `SOLVER_THREADS` default, and
   check that `SOLVER_MEMORY_LIMIT` 3g leaves headroom. Delete `/data/runs/measure/` afterwards.
3. During a run: `/health` answers within 0.5 s and sign-in within 1 s (SC-004); a geometry
   import starts within 10 s and takes within 20 % of its usual time (SC-003).
4. A deployment during a run ends the run as `worker_lost` (accepted limit, spec Assumptions).

The #21 O-ring model is generated locally from the partner's data and is never copied into the
repository or left on the VM after the measurement (AGENTS.md rule 8).
