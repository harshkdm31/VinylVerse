import numpy as np
import pytest
import soundfile as sf

from vinylverse.audio.ingest import SAMPLE_RATE, AudioError, load


def write_tone(path, seconds, sr=44100, channels=2, amp=0.3):
    t = np.arange(int(seconds * sr)) / sr
    tone = amp * np.sin(2 * np.pi * 220 * t)
    data = np.stack([tone] * channels, axis=1) if channels > 1 else tone
    sf.write(path, data, sr)
    return path


def test_loads_mono_resampled_and_normalised(tmp_path):
    audio = load(write_tone(tmp_path / "tone.wav", 20))
    assert audio.sr == SAMPLE_RATE
    assert audio.samples.ndim == 1
    assert abs(audio.duration - 20) < 0.05
    assert abs(np.abs(audio.samples).max() - 0.98) < 1e-3


def test_slice(tmp_path):
    audio = load(write_tone(tmp_path / "tone.wav", 20))
    assert abs(audio.slice(5, 12).duration - 7) < 1e-3


def test_refuses_too_short(tmp_path):
    with pytest.raises(AudioError, match="at least"):
        load(write_tone(tmp_path / "short.wav", 5))


def test_refuses_too_long(tmp_path, monkeypatch):
    from vinylverse.audio import ingest

    monkeypatch.setattr(ingest, "MAX_SECONDS", 18)
    with pytest.raises(AudioError, match="limit"):
        load(write_tone(tmp_path / "long.wav", 20))


def test_refuses_unknown_type(tmp_path):
    bad = tmp_path / "notes.txt"
    bad.write_text("not audio")
    with pytest.raises(AudioError, match="unsupported"):
        load(bad)


def test_refuses_silence(tmp_path):
    with pytest.raises(AudioError, match="silent"):
        load(write_tone(tmp_path / "quiet.wav", 20, amp=0.0))


def test_refuses_corrupt_file(tmp_path):
    bad = tmp_path / "broken.mp3"
    bad.write_bytes(b"\x00" * 4096)
    with pytest.raises(AudioError):
        load(bad)
