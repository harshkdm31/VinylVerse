import pytest

from test_clock import SHEET
from vinylverse.director import sandbox
from vinylverse.director.sandbox import sample_times, test_render as run_test_render
from vinylverse.scenes import example


def test_sample_times_cover_the_drop():
    times = sample_times(SHEET)
    assert times[0] == 0.0 and times[-1] == pytest.approx(3.95)
    assert 1.9 in times and 2.2 in times


def test_good_script_passes_with_frame_stats():
    check = run_test_render(example("let_it_ripple"), SHEET)
    assert check.ok, check.problems
    assert len(check.frames) == len(sample_times(SHEET))
    assert all(f["brightness"] > 0.05 for f in check.frames)
    assert any(f["motion"] > 0 for f in check.frames[1:])


def test_script_errors_come_back_as_problems():
    check = run_test_render('template("bloom")\nflash(at=nowhere)', SHEET)
    assert not check.ok and "unknown name 'nowhere'" in check.problems[0]


def test_a_render_that_hangs_is_stopped(monkeypatch):
    check = run_test_render(example("classic"), SHEET, timeout=0.01)
    assert not check.ok and "longer than" in check.problems[0]


def test_crash_is_reported():
    bad = dict(SHEET, energy=None)  # a broken energy curve crashes the worker mid-render
    check = run_test_render(example("classic"), bad)
    assert not check.ok and "failed" in check.problems[0]


def test_worker_cannot_write_big_files(tmp_path):
    import subprocess
    import sys

    target = tmp_path / "x.bin"
    code = f"open({str(target)!r}, 'wb').write(b'0' * {sandbox.FILE_SIZE * 2})"
    proc = subprocess.run([sys.executable, "-c", code], preexec_fn=sandbox._limits(5), capture_output=True)
    assert proc.returncode != 0
    assert not target.exists() or target.stat().st_size <= sandbox.FILE_SIZE


def test_maths_libraries_run_single_threaded(monkeypatch):
    import vinylverse.director.sandbox as sandbox

    seen = {}
    real = sandbox.subprocess.run

    def spy(cmd, **kw):
        seen.update(kw["env"])
        seen["cmd"] = cmd
        return real(cmd, **kw)

    monkeypatch.setattr(sandbox.subprocess, "run", spy)
    assert run_test_render(example("classic"), SHEET).ok
    assert seen["OPENBLAS_NUM_THREADS"] == seen["OMP_NUM_THREADS"] == "1"
    assert "faulthandler" in seen["cmd"]


def test_a_crash_is_reported_as_a_renderer_problem(monkeypatch):
    import sys

    import vinylverse.director.sandbox as sandbox

    monkeypatch.setattr(sandbox, "command",
                        lambda: [sys.executable, "-X", "faulthandler", "-c", "import ctypes; ctypes.string_at(0)"])
    check = run_test_render(example("classic"), SHEET)
    assert not check.ok and "crashed (SIGSEGV)" in check.problems[0] and "not the script's" in check.problems[0]
