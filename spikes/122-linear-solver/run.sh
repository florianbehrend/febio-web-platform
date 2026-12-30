#!/bin/sh
# Run one case of solver spike 3 (#122) and print its timing row.
#   ./run.sh <run name> <model.feb> <skyline|superlu_mt> [threads=2] [limit in s=0 (none)]
# The model comes from spikes/042-mesher-idealisation/build_feb.py (local, not in git).
# FEBIO_IMAGE can be set; the default image is built from docker/Dockerfile.
set -eu
# The model path may be relative to the caller's directory, so make it absolute before the cd.
model=$(cd "$(dirname "$2")" && pwd)/$(basename "$2")
cd "$(dirname "$0")"
name=$1; solver=$3; threads=${4:-2}; limit=${5:-0}
case "$solver" in
  skyline|superlu_mt) ;;
  *) echo "unknown solver: $solver (skyline or superlu_mt)" >&2; exit 2 ;;
esac
out="runs/$name"
mkdir -p "$out"
cp "$model" "$out/model.feb"
cp "$(dirname "$model")/info.json" "$out/" 2>/dev/null || true
# The linear solver is chosen in FEBio's configuration file, so the model input is the same
# for both solvers. nprocs is SuperLU_MT's own thread count.
if [ "$solver" = superlu_mt ]; then
  printf '<?xml version="1.0" encoding="ISO-8859-1"?>\n<febio_config version="3.0">\n\t<default_linear_solver type="superlu_mt"><nprocs>%s</nprocs></default_linear_solver>\n</febio_config>\n' "$threads" > "$out/febio.xml"
else
  printf '<?xml version="1.0" encoding="ISO-8859-1"?>\n<febio_config version="3.0">\n\t<default_linear_solver type="skyline"/>\n</febio_config>\n' > "$out/febio.xml"
fi
cmd="febio4 -i model.feb -cnf febio.xml -silent"
[ "$limit" != 0 ] && cmd="timeout -s TERM $limit $cmd"
docker run --rm --entrypoint /usr/bin/time -e OMP_NUM_THREADS="$threads" -v "$PWD/$out:/work" \
  "${FEBIO_IMAGE:-febio-spike:4.13-slu}" -v $cmd > "$out/stdout.txt" 2>&1 || rc=$?
# 124: stopped by the time limit; 1: FEBio ended with an error termination, which the row
# shows. Anything else (no image, a crash) is not a result.
case "${rc:-0}" in
  0|1|124) ;;
  *) echo "the run failed with exit code $rc, see $out/stdout.txt" >&2; exit "$rc" ;;
esac
python3 read_timing.py "$out"
