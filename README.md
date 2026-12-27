# VinylVerse

Upload a song, get a reel: an AI choreographs its chorus or drop into a beat-synced ASCII-art scene playing on a spinning vinyl.

> Status: early development. Milestone M0 (glyph renderer) is in progress.

## How it works

1. The song's best 15–30 seconds are picked (chorus or drop).
2. Audio analysis writes a timing sheet: tempo, beats, drop, sections, energy.
3. An LLM reads the lyrics, mood and timing and plans the scene.
4. The plan becomes a short scene script built from hand-made building blocks.
5. Every frame is drawn as text characters and encoded to MP4.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Requires Python 3.10+ and the Cairo library (`libcairo2` on Debian/Ubuntu, `cairo` on Homebrew).
