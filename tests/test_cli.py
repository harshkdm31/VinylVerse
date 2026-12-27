import cv2

from vinylverse.cli import main, render_still


def test_still_command_writes_an_image(tmp_path):
    out = tmp_path / "still.png"
    assert main(["still", "-o", str(out), "--scale", "0.25"]) == 0
    img = cv2.imread(str(out))
    assert img is not None and img.shape[0] > img.shape[1]  # portrait frame


def test_scene_only_crops_the_panel():
    full = render_still(scale=0.25)
    scene = render_still(scale=0.25, scene_only=True)
    assert scene.shape[0] < full.shape[0] and scene.shape[1] == full.shape[1]


def test_clip_command(tmp_path):
    import json
    import subprocess

    from synth import make_song, write_wav

    song = write_wav(make_song(bpm=124, seed=11), tmp_path / "song.wav")
    out = tmp_path / "out"
    assert main(["clip", song, "-o", str(out), "--scale", "0.25"]) == 0
    for name in ("timing.json", "segment.wav", "clip.mp4", "clip_silent.mp4"):
        assert (out / name).stat().st_size > 0
    timing = json.loads((out / "timing.json").read_text())
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                            str(out / "clip.mp4")], capture_output=True, text=True, check=True)
    assert abs(float(probe.stdout) - timing["segment"]["duration"]) < 0.15

    # Re-rendering can skip the analysis.
    assert main(["clip", song, "-o", str(out), "--scale", "0.25", "--reuse"]) == 0


def test_examples_command(capsys):
    assert main(["examples"]) == 0
    out = capsys.readouterr().out
    for name in ("classic", "last_snow", "let_it_ripple", "bloom"):
        assert name in out


def test_check_command(tmp_path, capsys):
    good = tmp_path / "good.py"
    good.write_text('"""Hi."""\ntemplate("bloom")\nrose(bloom=drop)\nflash(at=drop)')
    assert main(["check", str(good)]) == 0
    out = capsys.readouterr().out
    assert "ok - bloom (dusk), 2 effects" in out and "line   4  flash(at=8.00" in out

    bad = tmp_path / "bad.py"
    bad.write_text('template("bloom")\nimport os\nflash(at=later)')
    assert main(["check", str(bad)]) == 1
    err = capsys.readouterr().err
    assert "2 problem(s)" in err and "line 2:" in err and "line 3:" in err


def test_clip_with_example_and_bad_script(tmp_path, capsys):
    from synth import make_song, write_wav

    song = write_wav(make_song(bpm=124, seed=11), tmp_path / "song.wav")
    out = tmp_path / "out"
    assert main(["clip", song, "-o", str(out), "--scale", "0.2", "--example", "bloom"]) == 0
    assert "scene: bloom.py (bloom, dusk)" in capsys.readouterr().out

    bad = tmp_path / "bad.py"
    bad.write_text("template('bloom')\nflash(at=nowhere)")
    assert main(["clip", song, "-o", str(out), "--scale", "0.2", "--reuse", "--script", str(bad)]) == 1
    assert "error in bad.py" in capsys.readouterr().err
