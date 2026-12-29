#!/bin/sh
# Run the tests marked "solver" inside the solver image, where FEBio is installed (spec 010,
# REQ-RN-002, research R11). The backend folder is mounted read-only; pytest is installed into
# a throw-away copy of the container, never into the image.
#
#   backend/tests/solver/run_in_solver_image.sh IMAGE [pytest arguments]
set -eu
image="$1"
shift
backend="$(cd "$(dirname "$0")/../.." && pwd)"
docker run --rm --entrypoint sh -v "$backend:/work:ro" -w /work \
  -e DATABASE_URL=postgresql+psycopg://unused:unused@localhost:5432/unused \
  -e BROKER_URL=redis://localhost:6379/0 \
  -e STORAGE_DIR=/tmp/storage \
  -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONPATH=/work/src -e SOLVER_TESTS_REQUIRED=1 \
  "$image" -c '
    python -m ensurepip --upgrade >/dev/null &&
    python -m pip install --quiet --disable-pip-version-check pytest httpx &&
    python -m pytest -p no:cacheprovider -o addopts="" -m solver "$@"
  ' sh "$@"
