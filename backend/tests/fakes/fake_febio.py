#!/usr/bin/env python3
"""Fake FEBio for adapter tests (spec 008 research R14). Linux and macOS; no dependencies.

Usage like FEBio: ``fake_febio.py -i model.feb``. Writes ``model.log`` in the format of FEBio
4.13.0 (see ``tests/fixtures/febio/smoke_ok.log``) and ``cube_rz.txt``.

Environment:

- ``FAKE_FEBIO_MODE``: ``ok`` (default), ``error`` (error termination, exit 1),
  ``exit1`` (normal termination but exit 1), ``no_status`` (exit 0, no termination line),
  ``stall`` (one step, a line on stderr, then nothing),
  ``ignore_term`` (ignores SIGTERM, runs forever),
  ``spawn_child`` (starts a child that runs forever, then runs forever itself),
  ``no_start`` (writes a loader error to stderr and exits 127 before creating its log).
- ``FAKE_FEBIO_STEPS`` (default 5), ``FAKE_FEBIO_STEP_SECONDS`` (default 0.01).
- ``FAKE_FEBIO_RZ``: total reaction force written to ``cube_rz.txt`` (default 0.02481).
- ``FAKE_FEBIO_VERSION`` (default 4.13.0).
- ``FAKE_FEBIO_GAP``: if set, the largest contact gap written to ``gap_seal.txt`` (spec 010).
- ``FAKE_FEBIO_STDERR_CHARS``: length of one more stderr line in the mode ``no_start``.
- ``FAKE_FEBIO_EXTRA_LINES``: lines of filler before the status, to test the excerpt.
"""

import ctypes
import os
import signal
import sys
import time
from pathlib import Path


def _set_name(name: str) -> None:
    """Name the process like the executable, so the left-over sweep finds it (Linux)."""
    if sys.platform.startswith("linux"):
        ctypes.CDLL(None).prctl(15, name[:15].encode(), 0, 0, 0)  # PR_SET_NAME


def _forever() -> None:
    while True:
        time.sleep(1)


def main() -> int:
    _set_name(Path(sys.argv[0]).name)
    model = Path(sys.argv[sys.argv.index("-i") + 1])
    mode = os.environ.get("FAKE_FEBIO_MODE", "ok")
    steps = int(os.environ.get("FAKE_FEBIO_STEPS", "5"))
    pace = float(os.environ.get("FAKE_FEBIO_STEP_SECONDS", "0.01"))
    version = os.environ.get("FAKE_FEBIO_VERSION", "4.13.0")
    Path("env.txt").write_text(
        f"OMP_NUM_THREADS={os.environ.get('OMP_NUM_THREADS')}\n"
        f"OMP_WAIT_POLICY={os.environ.get('OMP_WAIT_POLICY')}\n"
        f"LD_LIBRARY_PATH={os.environ.get('LD_LIBRARY_PATH')}\n"
        f"names={','.join(sorted(os.environ))}\n"
        f"cwd={Path.cwd()}\n"
    )
    if mode == "no_start":
        for i in range(30):
            sys.stderr.write(f"loader line {i}\n")
        sys.stderr.write("febio4: error while loading shared libraries: libfecore.so\n")
        if chars := int(os.environ.get("FAKE_FEBIO_STDERR_CHARS", "0")):
            sys.stderr.write("x" * chars + "\n")
        return 127
    log = model.with_suffix(".log").open("w", buffering=1)
    log.write("=" * 75 + "\n")
    log.write("      F I N I T E   E L E M E N T S   F O R   B I O M E C H A N I C S\n")
    log.write(f"  version {version}.fake\n")
    log.write("=" * 75 + "\n")

    if mode == "ignore_term":
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        log.write("===== beginning time step 1 : 0.2 =====\n")
        _forever()
    if mode == "spawn_child":
        pid = os.fork()
        if pid == 0:
            _set_name("fake_child")
            _forever()
        Path("child.pid").write_text(str(pid))
        _forever()

    for step in range(1, steps + 1):
        time.sleep(pace)
        t = step / steps
        log.write(f"===== beginning time step {step} : {t:g} =====\n")
        log.write(f"------- converged at time : {t:g}\n\n")
        if mode == "stall":
            sys.stderr.write("fake: stuck after step 1\n")
            sys.stderr.flush()
            _forever()
    rz = float(os.environ.get("FAKE_FEBIO_RZ", "0.02481"))
    with Path("cube_rz.txt").open("w") as data:
        data.write("*Step  = 5\n*Time  = 1\n*Data  = Rz\n")
        for node in (5, 6, 7, 8):
            data.write(f"{node},{rz / 4!r}\n")
    if "FAKE_FEBIO_GAP" in os.environ:
        with Path("gap_seal.txt").open("w") as gap:
            gap.write("*Step  = 5\n*Time  = 1\n*Data  = contact gap\n")
            gap.write(f"1,{os.environ['FAKE_FEBIO_GAP']}\n2,-0.01\n")
    for i in range(int(os.environ.get("FAKE_FEBIO_EXTRA_LINES", "0"))):
        log.write(f"filler line {i}\n")
    if mode == "error":
        log.write("------- failed to converge at time : 1\n")
        log.write(" E R R O R   T E R M I N A T I O N\n")
        return 1
    if mode == "no_status":
        return 0
    log.write(" N O R M A L   T E R M I N A T I O N\n")
    return 1 if mode == "exit1" else 0


if __name__ == "__main__":
    sys.exit(main())
