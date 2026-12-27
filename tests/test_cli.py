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
