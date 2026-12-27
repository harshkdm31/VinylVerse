import json
import subprocess

import numpy as np
import pytest
import soundfile as sf

from test_clock import SHEET
from vinylverse.clock import Clock
from vinylverse.render import FrameSpec
from vinylverse.scenes import beat_vinyl
from vinylverse.video import VideoError, VideoWriter, mux_audio, render_clip


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,nb_frames,width,height",
                          "-show_entries", "format=duration", "-of", "json", str(path)],
                         capture_output=True, check=True).stdout
    return json.loads(out)


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    d = tmp_path_factory.mktemp("clip")
    clock = Clock.from_dict(SHEET)  # 4 s at 10 fps
    spec = FrameSpec().scaled(0.25)
    seen = []
    stats = render_clip(clock, beat_vinyl, d / "silent.mp4", spec, progress=lambda i, n: seen.append((i, n)))
    return d, clock, spec, stats, seen


def test_silent_clip_has_every_frame(clip):
    d, clock, spec, stats, seen = clip
    info = probe(d / "silent.mp4")
    (video,) = info["streams"]
    assert video["codec_name"] == "h264"
    assert (video["width"], video["height"]) == (spec.width, spec.height)
    assert int(video["nb_frames"]) == clock.n_frames == stats.frames
    assert seen[-1] == (clock.n_frames, clock.n_frames)


def test_audio_is_added_without_re_encoding(clip):
    d, clock, *_ = clip
    sr = 22050
    t = np.arange(int(clock.duration * sr)) / sr
    sf.write(d / "segment.wav", 0.3 * np.sin(2 * np.pi * 220 * t), sr)
    out = mux_audio(d / "silent.mp4", d / "segment.wav", d / "clip.mp4")
    kinds = {s["codec_type"]: s["codec_name"] for s in probe(out)["streams"]}
    assert kinds == {"video": "h264", "audio": "aac"}
    assert abs(float(probe(out)["format"]["duration"]) - clock.duration) < 0.15


def test_writer_rejects_wrong_frames(tmp_path):
    with pytest.raises(VideoError):
        with VideoWriter(tmp_path / "x.mp4", 64, 64, 10) as w:
            w.write(np.zeros((32, 32, 3), np.uint8))


def test_writer_needs_even_sizes(tmp_path):
    with pytest.raises(VideoError):
        VideoWriter(tmp_path / "x.mp4", 63, 64, 10)


def test_clip_with_code_panel(tmp_path):
    from vinylverse.panel import CodePanel
    from vinylverse.render import panel_size
    from vinylverse.scenes import example, load_scene, scripted

    clock = Clock.from_dict(SHEET)
    spec = FrameSpec().scaled(0.25)
    scene_spec = load_scene(example("classic"), clock)
    code = CodePanel(scene_spec, clock, *panel_size(spec))
    stats = render_clip(clock, scripted(scene_spec), tmp_path / "p.mp4", spec, panel=code.render)
    assert stats.frames == clock.n_frames
