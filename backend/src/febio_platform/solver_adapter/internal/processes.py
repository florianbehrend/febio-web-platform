"""Starting and stopping solver processes (spec 008 research R5, R6).

The solver runs as ``timeout --signal=TERM --kill-after=30s <limit> <solver> -i <file>`` in a
new session, so the whole process group can be stopped at once. The wrapper is the backstop
for a pool process that no longer reacts; the job's own soft time limit fires 15 s earlier.

Before ``exec`` the child asks the kernel to send it ``SIGTERM`` when the pool process dies
(``PR_SET_PDEATHSIG``) and raises its own ``oom_score_adj`` to 1000, so the solver, not the
worker, is the first victim when the container reaches its memory limit (REQ-SR-026). The
parent-death signal is not inherited by the solver itself: it reaches ``timeout``, which
relays ``SIGTERM`` to the solver (REQ-SR-036). ``oom_score_adj`` is inherited. Both are Linux
only and no-ops elsewhere. A sweep for left-over solver processes before each run catches
anything that still survived.

The solver's stderr (and the wrapper's) goes to a file in the run directory, so a solver that
cannot even start, such as one missing a shared library, still says why (REQ-SR-078). Its
shared libraries are found through ``LD_LIBRARY_PATH=<executable>/../lib``, set for the solver
alone rather than for every service of the image (REQ-SR-077).

Return codes of ``timeout`` through ``Popen`` (research R6), measured for GNU coreutils 9.7
(the worker image) and uutils 0.10 (the Ubuntu 26.04 CI runner):

=========================================  ==========  ===========
case                                       GNU 9.7     uutils 0.10
=========================================  ==========  ===========
the adapter's stop (SIGTERM to the group)  −15         124
limit fired, child obeyed ``SIGTERM``      124         124
limit fired, child needed ``SIGKILL``      −9          137
child SIGKILLed from outside               −9          −9
child ended by another signal (SIGSEGV)    −11         −11
=========================================  ==========  ===========

So 124 does not by itself mean the time limit; the adapter's own stop is classified first.
"""

import ctypes
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Mapping
from pathlib import Path

import structlog

log = structlog.get_logger(__name__)

#: The wrapper's limit is the job's maximum run time plus this (research R6).
WRAPPER_EXTRA_SECONDS = 15
#: ``--kill-after`` of the wrapper.
WRAPPER_KILL_AFTER_SECONDS = 30
#: Time between ``SIGTERM`` and ``SIGKILL`` when the adapter stops a run (REQ-SR-030).
STOP_GRACE_SECONDS = 10.0

#: ``timeout``'s code when its limit fired and the child obeyed ``SIGTERM``.
RC_TIME_LIMIT = 124
#: Codes of a SIGKILLed child (ambiguous: wrapper's ``--kill-after`` or a kill from outside);
#: 137 from uutils ``timeout`` after ``--kill-after``.
RC_KILLED = frozenset({137, -signal.SIGKILL})

_PR_SET_PDEATHSIG = 1
_IS_LINUX = sys.platform.startswith("linux")


def describe_exit(code: int | None) -> str:
    """How the solver exited, naming the signal when a signal ended it (REQ-SR-078).

    A negative return code is the signal itself. The ``timeout`` wrapper's 124 follows a
    ``SIGTERM`` (its time limit, or with uutils also the adapter's own stop), and 137 a
    ``SIGKILL``. Why the run stopped is the stop reason's job, not this text's.
    """
    if code is None:
        return "no exit code"
    if code < 0:
        try:
            name = f" ({signal.Signals(-code).name})"
        except ValueError:
            name = ""
        return f"ended by signal {-code}{name}"
    if code == RC_TIME_LIMIT:
        return f"exit code {code}, ended by signal 15 (SIGTERM)"
    if code in RC_KILLED:
        return f"exit code {code}, ended by signal 9 (SIGKILL)"
    return f"exit code {code}"


class StartError(OSError):
    """The solver or the ``timeout`` wrapper cannot be started."""


def _prepare_child() -> None:  # pragma: no cover - runs in the forked child before exec
    """Parent-death signal and OOM score; runs between fork and exec (Linux only)."""
    if not _IS_LINUX:
        return
    libc = ctypes.CDLL(None, use_errno=True)
    libc.prctl(_PR_SET_PDEATHSIG, signal.SIGTERM, 0, 0, 0)
    try:
        with open("/proc/self/oom_score_adj", "w") as handle:  # noqa: PTH123
            handle.write("1000")
    except OSError:
        pass


def resolve(executable: str) -> str:
    """Absolute path of an executable on PATH, or :class:`StartError`."""
    found = shutil.which(executable)
    if found is None:
        raise StartError(f"{executable} is not installed or not executable")
    return found


def library_dir(solver: str) -> Path | None:
    """``<prefix>/lib`` of a solver installed as ``<prefix>/bin/<name>``, if it exists."""
    lib = Path(solver).resolve().parent.parent / "lib"
    return lib if lib.is_dir() else None


def start(
    executable: str,
    input_name: str,
    cwd: Path,
    *,
    limit_seconds: int,
    env: Mapping[str, str],
    stderr_file: Path,
) -> subprocess.Popen[bytes]:
    """Start the solver under the ``timeout`` wrapper in its own session.

    ``env`` is the solver's whole environment; ``LD_LIBRARY_PATH`` is added from
    :func:`library_dir`. stderr is written to ``stderr_file``.
    """
    wrapper = resolve("timeout")
    solver = resolve(executable)
    full_env = dict(env)
    lib = library_dir(solver)
    if lib is not None:
        full_env["LD_LIBRARY_PATH"] = str(lib)
    args = [
        wrapper,
        "--signal=TERM",
        f"--kill-after={WRAPPER_KILL_AFTER_SECONDS}s",
        f"{limit_seconds}s",
        solver,
        "-i",
        input_name,
    ]
    # preexec_fn is only safe in a single-threaded process (the Celery pool process is). If a
    # future change adds threads, start without it: the process group and the left-over
    # sweep still apply, but not the parent-death signal and the OOM score (plan Risks).
    threads = threading.active_count()
    child_setup = _prepare_child if threads == 1 else None
    if child_setup is None:
        log.warning("solver_start_without_child_setup", threads=threads)
    try:
        with stderr_file.open("wb") as stderr:  # the child keeps its own copy of the handle
            return subprocess.Popen(  # noqa: S603  (fixed argument list, no shell)
                args,
                cwd=cwd,
                env=full_env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=stderr,
                start_new_session=True,
                preexec_fn=child_setup,  # noqa: PLW1509  (only when single-threaded, see above)
            )
    except OSError as exc:
        raise StartError(f"{executable} could not be started: {exc}") from exc


def stop_group(process: subprocess.Popen[bytes], grace_seconds: float = STOP_GRACE_SECONDS) -> None:
    """``SIGTERM`` to the process group, ``SIGKILL`` after ``grace_seconds``; then reap."""
    pgid = process.pid  # start_new_session: the wrapper leads its own group
    _signal_group(pgid, signal.SIGTERM)
    try:
        process.wait(timeout=grace_seconds)
    except subprocess.TimeoutExpired:
        pass
    # The wrapper may be gone while the solver still runs (it ignored SIGTERM): kill the
    # whole group in any case.
    _signal_group(pgid, signal.SIGKILL)
    process.wait()
    _wait_group_gone(pgid, timeout=grace_seconds)


def kill_group(pgid: int) -> None:
    """``SIGKILL`` whatever is left in a process group whose leader has ended."""
    _signal_group(pgid, signal.SIGKILL)


def _signal_group(pgid: int, sig: signal.Signals) -> None:
    try:
        os.killpg(pgid, sig)
    except (ProcessLookupError, PermissionError):
        pass


def _wait_group_gone(pgid: int, timeout: float) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            os.killpg(pgid, 0)
        except (ProcessLookupError, PermissionError):
            return
        time.sleep(0.05)


def sweep_leftovers(executable: str) -> list[int]:
    """Kill processes of the solver left from an earlier run of this user (Linux only).

    The solver worker runs one job at a time, so any solver process found when a run starts
    is a left-over (REQ-SR-036).
    """
    if not _IS_LINUX:
        return []
    name = Path(executable).name[:15]  # /proc/<pid>/comm is cut at 15 characters
    uid = os.getuid()
    killed: list[int] = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            if (entry / "comm").read_text().strip() != name or entry.stat().st_uid != uid:
                continue
            pid = int(entry.name)
            os.kill(pid, signal.SIGKILL)
            killed.append(pid)
        except (OSError, ValueError):
            continue
    if killed:
        log.warning("solver_leftover_killed", pids=killed)
    return killed
