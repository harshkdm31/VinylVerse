"""Lyrics by transcription, with faster-whisper (optional: pip install "vinylverse[lyrics]").

Works for any song, including ones no lyrics database knows, but sung words
are hard to hear: expect mistakes, especially in dense mixes. The model
runs on the CPU; the first run downloads it (a few hundred MB for "small").
"""

from __future__ import annotations

from .lines import LyricLine
from .lrclib import Lyrics, LyricsError

DEFAULT_MODEL = "small"
_MODELS: dict[str, object] = {}


def transcribe(audio_path: str, model_size: str = DEFAULT_MODEL, language: str | None = None) -> Lyrics:
    """Timed lines (in song time) heard in an audio file."""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        raise LyricsError('transcription needs faster-whisper: pip install "vinylverse[lyrics]"') from None
    if model_size not in _MODELS:
        _MODELS[model_size] = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, _info = _MODELS[model_size].transcribe(
        str(audio_path), language=language, vad_filter=True, beam_size=5, condition_on_previous_text=False)
    lines = [LyricLine(round(float(s.start), 3), round(float(s.end), 3), s.text.strip())
             for s in segments if s.text and s.text.strip()]
    return Lyrics(f"whisper:{model_size}", lines)
