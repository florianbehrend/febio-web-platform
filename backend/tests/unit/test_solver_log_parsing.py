"""Spec 008: reading FEBio's input and log (REQ-SR-012, REQ-SR-013, REQ-SR-014; research R3).

The fixtures are real FEBio 4.13.0 output: the smoke model, and the same cube compressed by
150 %, which ends with an error.
"""

import sys
import threading
from collections.abc import Callable
from pathlib import Path

import pytest

from febio_platform.solver_adapter import smoke_model_path
from febio_platform.solver_adapter.internal import febio_log

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "febio"


def _read(name: str) -> febio_log.LogState:
    reader = febio_log.LogReader(FIXTURES / name)
    reader.finish()
    return reader.state


def test_req_sr_012_progress_from_converged_lines() -> None:
    state = _read("smoke_ok.log")
    assert state.converged_steps == 5
    assert state.sim_time == pytest.approx(1.0)
    assert state.normal_termination
    assert not state.error_termination
    assert state.version == "4.13.0"


def test_req_sr_013_error_termination_detected() -> None:
    state = _read("error.log")
    assert state.error_termination
    assert not state.normal_termination
    assert state.sim_time is None  # the only step failed to converge
    assert state.converged_steps == 0


def test_req_sr_012_reader_reads_only_new_lines(tmp_path: Path) -> None:
    log = tmp_path / "model.log"
    log.write_text("------- converged at time : 0.2\n------- converged at ti")
    reader = febio_log.LogReader(log)
    assert reader.poll() == 1
    assert reader.state.sim_time == pytest.approx(0.2)
    with log.open("a") as handle:
        handle.write("me : 0.4\n")
    assert reader.poll() == 1
    assert reader.state.sim_time == pytest.approx(0.4)
    assert reader.poll() == 0


def test_req_sr_012_missing_log_is_no_progress(tmp_path: Path) -> None:
    reader = febio_log.LogReader(tmp_path / "none.log")
    assert reader.poll() == 0
    assert reader.state.sim_time is None


def test_req_sr_012_total_time_from_control() -> None:
    assert febio_log.total_time(smoke_model_path()) == pytest.approx(1.0)


@pytest.mark.parametrize(
    "content",
    ["<febio_spec><Control/></febio_spec>", "not xml", "<febio_spec><Control>"],
)
def test_req_sr_010_unreadable_or_timeless_input_rejected(tmp_path: Path, content: str) -> None:
    model = tmp_path / "m.feb"
    model.write_text(content)
    with pytest.raises(febio_log.InputError):
        febio_log.total_time(model)


def test_req_sr_014_excerpt_ends_with_status_line() -> None:
    text = febio_log.excerpt(FIXTURES / "smoke_ok.log")
    lines = text.splitlines()
    assert len(lines) <= 100
    assert lines[-1].strip() == "N O R M A L   T E R M I N A T I O N"


def _stderr(tmp_path: Path, content: bytes) -> Path:
    path = tmp_path / "solver-stderr.txt"
    path.write_bytes(content)
    return path


def test_req_sr_078_error_excerpt_keeps_last_20_non_blank_lines(tmp_path: Path) -> None:
    path = _stderr(tmp_path, b"".join(b"line %d\n\n" % i for i in range(30)))
    assert febio_log.error_excerpt(path).splitlines() == [f"line {i}" for i in range(10, 30)]


def test_req_sr_078_error_excerpt_cuts_long_lines(tmp_path: Path) -> None:
    """Review of #146: a line had no limit, so it reached the log event in full."""
    path = _stderr(tmp_path, b"short\n" + b"x" * 501 + b"\n" + b"y" * 500 + b"\n")
    lines = febio_log.error_excerpt(path).splitlines()
    assert lines == ["short", "x" * 499 + "…", "y" * 500]


def test_req_sr_078_error_excerpt_drops_the_line_cut_by_the_read_limit(tmp_path: Path) -> None:
    path = _stderr(tmp_path, b"a" * 20_000 + b"\nlast message\n")
    assert febio_log.error_excerpt(path) == "last message"


@pytest.mark.parametrize("end", [b"", b"\n", b"\n\n"])
def test_req_sr_078_error_excerpt_of_one_huge_line_is_bounded(tmp_path: Path, end: bytes) -> None:
    path = _stderr(tmp_path, b"z" * 1_000_000 + end)
    assert febio_log.error_excerpt(path) == "z" * 499 + "…"


def test_req_sr_078_error_excerpt_survives_a_cut_character(tmp_path: Path) -> None:
    path = _stderr(tmp_path, "ü".encode() * 10_000 + b"x")  # the read starts inside an "ü"
    text = febio_log.error_excerpt(path)
    assert len(text) == 500


def test_req_sr_078_error_excerpt_of_missing_or_empty_file_is_empty(tmp_path: Path) -> None:
    assert febio_log.error_excerpt(tmp_path / "missing.txt") == ""
    assert febio_log.error_excerpt(_stderr(tmp_path, b"")) == ""


def _log(tmp_path: Path, content: bytes) -> Path:
    path = tmp_path / "model.log"
    path.write_bytes(content)
    return path


def test_req_sr_014_excerpt_keeps_last_100_non_blank_lines(tmp_path: Path) -> None:
    path = _log(tmp_path, b"".join(b"step %d\n\n" % i for i in range(150)))
    assert febio_log.excerpt(path).splitlines() == [f"step {i}" for i in range(50, 150)]


def test_req_sr_014_excerpt_cuts_long_lines(tmp_path: Path) -> None:
    """Issue #154: a line of the log had no limit and reached the job's error message."""
    path = _log(tmp_path, b"step 1\n" + b"E" * 501 + b"\n" + b"N" * 500 + b"\n")
    assert febio_log.excerpt(path).splitlines() == ["step 1", "E" * 499 + "…", "N" * 500]


@pytest.mark.parametrize("end", [b"", b"\n"])
def test_req_sr_014_excerpt_of_one_huge_line_is_bounded(tmp_path: Path, end: bytes) -> None:
    path = _log(tmp_path, b"step 1\n" + b"E" * 5_000_000 + end)
    assert febio_log.excerpt(path) == "E" * 499 + "…"


def test_req_sr_014_excerpt_holds_100_lines_of_full_length(tmp_path: Path) -> None:
    path = _log(tmp_path, b"".join(b"%03d" % i + b"x" * 497 + b"\n" for i in range(120)))
    lines = febio_log.excerpt(path).splitlines()
    assert len(lines) == 100
    assert lines[0].startswith("020") and lines[-1].startswith("119")


def test_req_sr_014_excerpt_of_missing_or_empty_file_is_empty(tmp_path: Path) -> None:
    assert febio_log.excerpt(tmp_path / "missing.log") == ""
    assert febio_log.excerpt(_log(tmp_path, b"")) == ""


@pytest.mark.parametrize("excerpt", [febio_log.excerpt, febio_log.error_excerpt])
def test_req_sr_014_req_sr_078_excerpts_replace_control_characters(
    tmp_path: Path, excerpt: Callable[[Path], str]
) -> None:
    """A PostgreSQL text column does not accept NUL, and a terminal obeys escape sequences."""
    path = _log(tmp_path, b"\x1b[31mred\x1b[0m\x00 a\tb \x7f\xc2\x85 end\n")
    text = excerpt(path)
    assert text == "\ufffd[31mred\ufffd[0m\ufffd a\tb \ufffd\ufffd end"


def _window_file(tmp_path: Path, read_bytes: int, *, on_newline: bool, end: bytes = b"\n") -> Path:
    """A file whose last ``read_bytes`` start at a line start, or on the line end before it.

    ``end`` is the line end before and after the first line of the window.
    """
    tail = (end[-1:] if on_newline else b"") + b"complete first line" + end + b"m\n" * 5
    tail += b"y" * (read_bytes - len(tail) - 1) + b"\n"
    before = end[:-1] if on_newline else end
    return _log(tmp_path, b"x" * 100 + before + tail)


@pytest.mark.parametrize("end", [b"\n", b"\r", b"\r\n"])
@pytest.mark.parametrize("on_newline", [False, True])
@pytest.mark.parametrize(
    ("excerpt", "read_bytes"),
    [
        (febio_log.excerpt, febio_log.EXCERPT_READ_BYTES),
        (febio_log.error_excerpt, febio_log.ERROR_READ_BYTES),
    ],
)
def test_req_sr_014_req_sr_078_complete_first_line_of_the_window_is_kept(
    tmp_path: Path,
    excerpt: Callable[[Path], str],
    read_bytes: int,
    on_newline: bool,
    end: bytes,
) -> None:
    """Reviews of #153 and #155: only a line that the read limit really cut is dropped.

    The window starts at the first line, or on the last byte of the line end before it; a
    line ends at a line feed, a carriage return or both.
    """
    path = _window_file(tmp_path, read_bytes, on_newline=on_newline, end=end)
    assert excerpt(path).splitlines()[0] == "complete first line"


@pytest.mark.parametrize("end", [b"\n", b"\r", b"\r\n"])
@pytest.mark.parametrize(
    ("excerpt", "read_bytes"),
    [
        (febio_log.excerpt, febio_log.EXCERPT_READ_BYTES),
        (febio_log.error_excerpt, febio_log.ERROR_READ_BYTES),
    ],
)
def test_req_sr_014_req_sr_078_line_cut_by_the_read_limit_is_dropped(
    tmp_path: Path, excerpt: Callable[[Path], str], read_bytes: int, end: bytes
) -> None:
    path = _log(tmp_path, b"a" * (read_bytes + 4_000) + end + b"last message\n")
    assert excerpt(path) == "last message"


@pytest.mark.parametrize("excerpt", [febio_log.excerpt, febio_log.error_excerpt])
@pytest.mark.parametrize(
    "character",
    ["\u2028", "\u2029", "\u200e", "\u200f", "\u202a", "\u202e", "\u2066", "\u2069"],
)
def test_req_sr_014_req_sr_078_excerpts_replace_line_separators_and_bidi_controls(
    tmp_path: Path, excerpt: Callable[[Path], str], character: str
) -> None:
    """Review of #155: callers take the last line with ``str.splitlines``, which also splits
    at U+2028 and U+2029, and a bidi control reverses the text where it is shown."""
    path = _log(tmp_path, f"Error termination{character}detail\n".encode())
    text = excerpt(path)
    assert text == "Error termination\ufffddetail"
    assert text.splitlines() == [text]


def test_req_sr_014_excerpt_of_multi_byte_text_has_fewer_lines(tmp_path: Path) -> None:
    """Review of #155: the read limit counts bytes, so full lines of 3-byte characters give
    fewer than 100 lines; each one is complete and the last line of the log is the last."""
    line = "\u4e2d" * febio_log.LINE_CHARS
    path = _log(tmp_path, "".join(f"{line}\n" for _ in range(200)).encode() + b"last\n")
    lines = febio_log.excerpt(path).splitlines()
    per_line = len(line.encode()) + 1
    assert len(lines) == (febio_log.EXCERPT_READ_BYTES - len(b"last\n")) // per_line + 1
    assert len(lines) < febio_log.EXCERPT_LINES
    assert lines[-1] == "last"
    assert all(entry == line for entry in lines[:-1])


def _state_of(tmp_path: Path, content: bytes) -> febio_log.LogState:
    reader = febio_log.LogReader(_log(tmp_path, content))
    reader.finish()
    return reader.state


def test_req_sr_012_req_sr_014_progress_message_has_no_control_characters(
    tmp_path: Path,
) -> None:
    """#159: the message reaches the job record, and PostgreSQL text does not accept NUL."""
    state = _state_of(tmp_path, b"ERROR \x00 bad \x1b[31mvalue\x1b[0m\xe2\x80\xa8next\n")
    assert state.last_message == "ERROR \ufffd bad \ufffd[31mvalue\ufffd[0m\ufffdnext"


@pytest.mark.parametrize("end", [b"\n", b""])
def test_req_sr_012_req_sr_014_progress_message_of_a_huge_line_is_cut(
    tmp_path: Path, end: bytes
) -> None:
    """#159: a line of any length gives a message of at most ``LINE_CHARS`` characters."""
    state = _state_of(tmp_path, b"ERROR " + b"x" * 2_000_000 + end)
    assert len(state.last_message) == febio_log.LINE_CHARS
    assert state.last_message.startswith("ERROR xxx")
    assert state.last_message.endswith("…")


def test_req_sr_012_req_sr_014_lines_around_a_huge_line_are_still_read(tmp_path: Path) -> None:
    """#159: cutting a long line loses neither that line's start nor the lines after it."""
    content = (
        b"------- converged at time : 0.2" + b" " * 300_000 + b"padding\n"
        b"y" * 300_000 + b"\n"
        b"------- converged at time : 0.4\r\n"
        b" N O R M A L   T E R M I N A T I O N\n"
    )
    state = _state_of(tmp_path, content)
    assert state.converged_steps == 2
    assert state.sim_time == pytest.approx(0.4)
    assert state.normal_termination


def test_req_sr_012_carriage_return_ends_a_line_of_the_running_log(tmp_path: Path) -> None:
    """#159: a progress bar that only uses carriage returns does not hide the next step."""
    path = _log(tmp_path, b"10 %\r20 %\r------- converged at time : 0.2\r30 %")
    reader = febio_log.LogReader(path)
    assert reader.poll() == 1
    assert reader.state.sim_time == pytest.approx(0.2)


def test_req_sr_012_reader_memory_is_bounded_without_line_ends(tmp_path: Path) -> None:
    """#159: output without any line end, such as a dump, does not grow the reader's
    buffer; the file is read in pieces."""
    import tracemalloc

    path = _log(tmp_path, b"x" * (24 * 1024 * 1024))
    reader = febio_log.LogReader(path)
    tracemalloc.start()
    try:
        with path.open("ab") as handle:
            handle.write(b"\n------- converged at time : 0.2\n")
        # one poll reads at most POLL_READ_BYTES (issue #168), so the step comes after a few
        polls = [reader.poll() for _ in range(24 * 1024 * 1024 // febio_log.POLL_READ_BYTES + 1)]
        assert sum(polls) == 1
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < 2 * 1024 * 1024
    assert reader.state.sim_time == pytest.approx(0.2)


def test_req_sr_012_character_split_between_two_reads_is_kept(tmp_path: Path) -> None:
    """#159: a multi-byte character whose bytes arrive in two polls is not replaced."""
    path = _log(tmp_path, b"ERROR caf\xc3")
    reader = febio_log.LogReader(path)
    reader.poll()
    with path.open("ab") as handle:
        handle.write(b"\xa9 \xe4\xb8")
    reader.poll()
    with path.open("ab") as handle:
        handle.write(b"\xad\n")
    reader.poll()
    assert reader.state.last_message == "ERROR café 中"


def test_req_sr_012_incomplete_character_at_the_end_is_replaced(tmp_path: Path) -> None:
    """A log that ends inside a multi-byte character still gives its last line."""
    reader = febio_log.LogReader(_log(tmp_path, b"ERROR caf\xc3"))
    reader.finish()
    reader.finish()  # the adapter calls it once per reader of the result
    assert reader.state.last_message == "ERROR caf\ufffd"


@pytest.mark.parametrize(
    "line",
    [
        b"ERROR " + b"x" * 494 + b" " + b"y" * 100,  # the 501st character is a blank
        b"ERROR " + b"x" * 400 + b" " * 200 + b"y" * 100,  # only blanks at the cut
        b" " * 300 + b"ERROR " + b"x" * 600,  # blanks at the start are not kept
    ],
)
def test_req_sr_012_cut_progress_message_is_marked_whatever_is_at_the_cut(
    tmp_path: Path, line: bytes
) -> None:
    """Review of #162: stripping blanks must not hide that the line was longer."""
    message = _state_of(tmp_path, line + b"\n").last_message
    assert message.startswith("ERROR x")
    assert message.endswith("…")
    assert len(message) <= febio_log.LINE_CHARS


def test_req_sr_012_blanks_at_the_start_take_no_room(tmp_path: Path) -> None:
    """Review of #162: a status line behind many blanks is still read whole."""
    state = _state_of(tmp_path, b" " * 600 + b"converged at time : 0.125\n")
    assert (state.sim_time, state.converged_steps) == (0.125, 1)
    assert state.last_message == "converged at time : 0.125"


def test_req_sr_012_time_cut_by_the_line_limit_is_not_used(tmp_path: Path) -> None:
    """Review of #162: where the limit cuts the number ("0.125" kept as "0.1"), the step
    counts, but the simulation time stays what the line before gave."""
    cut = b"x" * 478 + b"converged at time : 0.125\n"
    state = _state_of(tmp_path, b"converged at time : 0.05\n" + cut)
    assert (state.sim_time, state.converged_steps) == (0.05, 2)


def test_req_sr_012_character_split_between_two_finishes_is_kept(tmp_path: Path) -> None:
    """Review of #162: the adapter finishes the reader when it stops the run and again when
    it collects the result; FEBio may write in between."""
    path = _log(tmp_path, b"ERROR caf\xc3")
    reader = febio_log.LogReader(path)
    reader.finish()
    assert reader.state.last_message == "ERROR caf\ufffd"
    with path.open("ab") as handle:
        handle.write(b"\xa9 au lait\nERROR last\xe2\x80")
    reader.finish()
    assert reader.state.last_message == "ERROR last\ufffd"
    with path.open("ab") as handle:
        handle.write(b"\xa6\n")
    assert reader.poll() == 0
    assert reader.state.last_message == "ERROR last…"


def test_req_sr_012_unfinished_line_is_counted_once(tmp_path: Path) -> None:
    """Review of #162: a status line without its line end is read by ``finish``, and not a
    second time when the line end arrives or ``finish`` is called again."""
    path = _log(tmp_path, b"converged at time : 0.5")
    reader = febio_log.LogReader(path)
    reader.finish()
    reader.finish()
    assert (reader.state.sim_time, reader.state.converged_steps) == (0.5, 1)
    with path.open("ab") as handle:
        handle.write(b"5\n N O R M A L   T E R M I N A T I O N")
    assert reader.poll() == 0  # the same step, now with its whole time
    reader.finish()
    state = reader.state
    assert (state.sim_time, state.converged_steps, state.normal_termination) == (0.55, 1, True)
    assert reader.poll() == 0
    assert reader.state.normal_termination


def test_req_sr_012_progress_message_of_a_whole_line_has_no_mark(tmp_path: Path) -> None:
    state = _state_of(tmp_path, b"ERROR " + b"x" * 494 + b"   \nERROR short\n")
    assert state.last_message == "ERROR short"
    assert not _state_of(tmp_path, b"ERROR " + b"x" * 494 + b"\n").last_message.endswith("…")


def _steps(count: int) -> bytes:
    return b"".join(b"converged at time : %d\n" % n for n in range(1, count + 1))


def test_req_sr_012_one_poll_reads_a_bounded_part_of_the_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Issue #168: one poll reads at most ``POLL_READ_BYTES``; the next poll carries on."""
    monkeypatch.setattr(febio_log, "READ_CHUNK_BYTES", 1024)
    monkeypatch.setattr(febio_log, "POLL_READ_BYTES", 4096)
    reader = febio_log.LogReader(_log(tmp_path, _steps(2000)))  # about 50 kB
    shortest_line = len(b"converged at time : 1\n")
    seen = [reader.poll()]
    assert 0 < seen[0] <= 4096 // shortest_line
    while new := reader.poll():
        assert new <= 4096 // shortest_line + 1
        seen.append(new)
    assert sum(seen) == 2000
    assert len(seen) > 10
    assert reader.state.sim_time == 2000


def test_req_sr_012_finish_reads_to_the_end_whatever_the_poll_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Issue #168: the result of a run needs the whole log, so ``finish`` has no limit."""
    monkeypatch.setattr(febio_log, "POLL_READ_BYTES", 4096)
    reader = febio_log.LogReader(
        _log(tmp_path, _steps(2000) + b" N O R M A L   T E R M I N A T I O N")
    )
    reader.finish()
    assert reader.state.converged_steps == 2000
    assert reader.state.normal_termination


def test_req_sr_012_poll_and_finish_from_two_threads_read_every_line_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Issue #168: the adapter stops a run (``finish``) while another thread reports its
    progress (``poll``); no line may be lost or read twice."""
    monkeypatch.setattr(febio_log, "READ_CHUNK_BYTES", 64)
    reader = febio_log.LogReader(_log(tmp_path, _steps(3000)))
    start = threading.Barrier(4)
    failures: list[BaseException] = []

    def work(call: Callable[[], object]) -> None:
        try:
            start.wait()
            for _ in range(40):
                call()
        except BaseException as exc:  # reported below, in the test's thread
            failures.append(exc)

    threads = [threading.Thread(target=work, args=(c,)) for c in (reader.poll, reader.finish) * 2]
    interval = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)  # switch threads often, so that an unguarded reader mixes up
    try:
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
    finally:
        sys.setswitchinterval(interval)
    reader.finish()
    assert not failures
    assert (reader.state.converged_steps, reader.state.sim_time) == (3000, 3000)


def test_req_sr_034_reader_says_when_a_poll_stopped_at_the_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review of #169: the adapter must know that the reader is behind the log, so that it
    does not take the unread part for a stall."""
    monkeypatch.setattr(febio_log, "POLL_READ_BYTES", 4096)
    reader = febio_log.LogReader(_log(tmp_path, b"x" * 10000 + b"\n"))
    assert not reader.behind
    reader.poll()
    assert reader.behind
    reader.poll()
    assert reader.behind
    reader.poll()  # the rest, less than the limit
    assert not reader.behind
    reader.poll()
    assert not reader.behind


def test_req_sr_034_reader_is_not_behind_after_finish_or_without_a_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(febio_log, "POLL_READ_BYTES", 4096)
    path = _log(tmp_path, b"x" * 10000 + b"\n")
    reader = febio_log.LogReader(path)
    reader.poll()
    reader.finish()
    assert not reader.behind
    reader = febio_log.LogReader(path)
    reader.poll()
    path.unlink()
    reader.poll()
    assert not reader.behind
