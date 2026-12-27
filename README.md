# VinylVerse

Upload a song, get a reel: an AI choreographs its chorus or drop into a beat-synced ASCII-art scene playing on a spinning vinyl.

> **Status:** milestone M0 (glyph renderer) is done: the turntable room renders as a still. Beat-reactive clips come next (M1).

## How it works

1. The song's best 15–30 seconds are picked (chorus or drop).
2. Audio analysis writes a timing sheet: tempo, beats, drop, sections, energy.
3. An LLM reads the lyrics, mood and timing and plans the scene.
4. The plan becomes a short scene script built from hand-made building blocks.
5. Every frame is drawn as text characters and encoded to MP4.

Steps 1–5 are the plan; today the renderer (step 5) and the first set piece exist.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Requires Python 3.10+ and the Cairo library (`libcairo2` on Debian/Ubuntu, `cairo` on Homebrew). Glyphs use the DejaVu Sans Mono font, which most Linux systems ship; install it if your system lacks it.

## Usage

Render one frame of the turntable room:

```bash
vinylverse still                         # full 1080x1920 frame -> out/still.png
vinylverse still --scene-only -o room.png  # scene only, without the code-panel area
vinylverse still --scale 0.5             # half-size preview
vinylverse still --spin 1.2              # turn the record label
vinylverse still --no-glow               # skip the bloom pass
```

A full frame renders in about 0.3 s on a 2-core CPU.

## How the renderer works

A scene is two fields sampled once per character cell (5x8 pixels by default):

- **brightness** (0–1) picks the glyph: sparse characters for dark areas, dense ones for bright areas;
- **colour** (RGB) tints it.

Scenes are written as layers of signed-distance shapes in resolution-independent coordinates, so the same scene renders at any size. A dim underpaint behind the glyphs and a bloom pass on the brightest cells finish the frame.

```
src/vinylverse/
  glyphs.py              glyph atlas: character tiles sorted by ink coverage
  render.py              frame layout, cell grid, canvas, compositor, glow
  shapes.py              signed distance functions and masks
  scenes/turntable_room.py  the base set piece: room, desk, turntable
  cli.py                 the `vinylverse` command
tests/
  golden/                small reference renders (the only images in the repo)
```

## Development

```bash
pytest                                            # run all tests
VINYLVERSE_UPDATE_GOLDEN=1 pytest tests/test_golden.py   # after an intended visual change
```

The golden test fails on any visual change. If the change is intended, regenerate the fixture and include the new image in the PR so it gets reviewed.

Contribution rules:

- One logical change per commit; code runs and tests pass after every commit.
- Commit messages start with `feat:`, `fix:`, `refactor:`, `test:`, `docs:` or `chore:`.
- Never commit renders, audio or secrets; `.gitignore` covers them.

## Roadmap

| Milestone | What it adds |
| --- | --- |
| M0 | Glyph renderer and the turntable room still (done) |
| M1 | Audio analysis and a beat-reactive vinyl clip from an MP3 |
| M2 | Template library, scene language and the code panel |
| M3 | LLM director with sandboxed scene scripts |
| M4 | Web app with a job queue |
| M5 | Trending song and segment suggestions |
