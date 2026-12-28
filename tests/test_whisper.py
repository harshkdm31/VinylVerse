import sys
import types

import pytest

from vinylverse.lyrics import whisper
from vinylverse.lyrics.lrclib import LyricsError


class FakeSegment:
    def __init__(self, start, end, text):
        self.start, self.end, self.text = start, end, text


@pytest.fixture
def fake_whisper(monkeypatch):
    calls = {}

    class WhisperModel:
        def __init__(self, size, device, compute_type):
            calls["init"] = (size, device, compute_type)

        def transcribe(self, path, **options):
            calls["transcribe"] = (path, options)
            return iter([FakeSegment(1.0, 3.5, " hello there "), FakeSegment(4, 5, "  "),
                         FakeSegment(6.25, 9, "second line")]), None

    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=WhisperModel))
    monkeypatch.setattr(whisper, "_MODELS", {})
    return calls


def test_transcribes_into_timed_lines(fake_whisper):
    lyrics = whisper.transcribe("song.wav", model_size="base", language="en")
    assert lyrics.source == "whisper:base" and lyrics.synced
    assert [(l.start, l.end, l.text) for l in lyrics.lines] == [(1.0, 3.5, "hello there"), (6.25, 9.0, "second line")]
    assert fake_whisper["init"] == ("base", "cpu", "int8")
    path, options = fake_whisper["transcribe"]
    assert path == "song.wav" and options["vad_filter"] and options["language"] == "en"


def test_model_is_loaded_once(fake_whisper, monkeypatch):
    whisper.transcribe("a.wav")
    first = whisper._MODELS["small"]
    whisper.transcribe("b.wav")
    assert whisper._MODELS["small"] is first


def test_missing_dependency_has_a_clear_message(monkeypatch):
    monkeypatch.setitem(sys.modules, "faster_whisper", None)
    with pytest.raises(LyricsError, match=r'pip install "vinylverse\[lyrics\]"'):
        whisper.transcribe("song.wav")
