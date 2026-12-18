#!/bin/sh
# Build and run one case in the FEBio image of spike 1:  ./run.sh <run name> <build_feb.py arguments>
# FEBIO_IMAGE and FEBIO_THREADS can be set; PYTHON is the interpreter for build_feb.py.
set -eu
cd "$(dirname "$0")"
name=$1; shift
"${PYTHON:-python3}" build_feb.py --out "runs/$name" "$@"
docker run --rm -e OMP_NUM_THREADS="${FEBIO_THREADS:-2}" -v "$PWD/runs/$name:/work" \
  "${FEBIO_IMAGE:-febio-spike:4.13}" -i model.feb -silent > "runs/$name/stdout.txt" 2>&1 || true
"${PYTHON:-python3}" curve.py "runs/$name" | tail -1
