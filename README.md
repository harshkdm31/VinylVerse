# VinylVerse

Upload a song, get a reel: an AI choreographs its chorus or drop into a beat-synced ASCII-art scene playing on a spinning vinyl.

> **Status:** M1 is done: a song goes in and a beat-reactive vinyl clip comes out as MP4. Next is M2, the template library, scene language and code panel.

## How it works

1. The song's best 15–30 seconds are picked (chorus or drop).
2. Audio analysis writes a timing sheet: tempo, beats, drop, sections, energy.
3. An LLM reads the lyrics, mood and timing and plans the scene.
4. The plan becomes a short scene script built from hand-made building blocks.
5. Every frame is drawn as text characters and encoded to MP4.

Today steps 1, 2 and 5 exist, with one hand-built beat-reactive scene in place of steps 3 and 4.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Requires Python 3.10+, ffmpeg on your PATH, and the Cairo library (`libcairo2` on Debian/Ubuntu, `cairo` on Homebrew). Glyphs use the DejaVu Sans Mono font, which most Linux systems ship; install it if your system lacks it.

## Usage

Turn a song into a clip:

```bash
vinylverse clip song.mp3 -o out/              # out/clip.mp4, out/clip_silent.mp4, timing.json, segment.wav
vinylverse clip song.mp3 -o out/ --scale 0.5  # half-size preview, about 4x faster
vinylverse clip song.mp3 -o out/ --reuse      # re-render without re-analysing
```

The record turns at 33 1/3 RPM, every beat sends a ripple from the label to the rim (stronger on downbeats and loud passages, strongest on the drop), the lamp pulses with the beat, and the room flashes on the drop. `clip.mp4` has the segment's audio; `clip_silent.mp4` is the same video without it, for adding the song from a platform's licensed library when posting.

A full-size frame takes about 55 ms on 2 CPU cores, so a 23 s clip (697 frames at 30 fps) renders in about 40 s, plus a few seconds of analysis.

Render one frame of the turntable room:

```bash
vinylverse still                         # full 1080x1920 frame -> out/still.png
vinylverse still --scene-only -o room.png  # scene only, without the code-panel area
vinylverse still --scale 0.5             # half-size preview
vinylverse still --spin 1.2              # turn the record label
vinylverse still --no-glow               # skip the bloom pass
```

A full frame renders in about 0.3 s on a 2-core CPU.

Analyse a song and pick its best segment:

```bash
vinylverse analyze song.mp3 -o out/             # writes out/timing.json and out/segment.wav
vinylverse analyze song.mp3 --start 42 --end 64 # your own window, snapped to bar lines
vinylverse analyze song.mp3 --tempo-scale 2     # fix a song tracked at half tempo
```

Songs up to 10 minutes in any format ffmpeg reads. A 3-minute song takes a few seconds.

## The timing sheet

`timing.json` is what scenes are timed against. Every time is in seconds from the start of the segment, so a scene's t = 0 is the clip's first frame.

| Field | What it holds |
| --- | --- |
| `segment` | `start`, `end`, `duration` in the full song, and why it was picked |
| `bpm` | Tempo |
| `beats`, `downbeats` | Beat times, and the subset that starts each bar |
| `drop` | First drop inside the segment, or `null` |
| `sections` | `label` (same letter = sounds alike), `start`, `end`, `energy` |
| `fps`, `energy` | Loudness 0–1, one value per video frame |
| `bands` | `low`, `mid`, `high` band energy 0–1 per frame (a stand-in for stems) |
| `lyrics` | Empty for now; filled by the lyrics stage in M3 |

How the segment is picked: candidate windows of whole bars (4-bar phrases preferred, close to 20 s) score higher when they are loud, hold a drop 2–6 bars after the start, and start on a repeated section.

Known limits: like any beat tracker, fast songs (over ~150 BPM) can be tracked at half tempo, which `--tempo-scale 2` fixes. Very short sections (4 bars) between two big changes can merge into a neighbour.

## Writing a beat-reactive scene

A scene is a function `(grid, clock, t) -> Canvas`. The `Clock` answers musical questions about time `t`, so scenes never hard-code timestamps:

```python
clock.pulse(t)          # 1.0 on a beat, decaying after it
clock.beat_phase(t)     # 0..1 through the current beat
clock.energy_at(t)      # loudness 0..1; clock.band_at("low", t) for the bass
clock.since_drop(t)     # seconds since the drop, or None before it
clock.section_at(t)     # the current section: label, start, end, energy
```

`scenes/beat_vinyl.py` is the worked example.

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
  scenes/beat_vinyl.py   the turntable room driven by a timing sheet: spin, ripples, lamp, flash
  clock.py               scene-side view of timing.json: beat phase, pulse, energy, drop
  video.py               frame loop, ffmpeg encoding, audio muxing
  audio/ingest.py        decode, validate and normalise uploads (ffmpeg)
  audio/beats.py         tempo, beats, downbeats
  audio/energy.py        loudness and band curves per video frame
  audio/structure.py     sections, repeats, drops
  audio/segment.py       pick or snap the 15-30 s window
  audio/timing.py        build and write timing.json
  cli.py                 the `vinylverse` command
tests/
  synth.py               generates test songs with known beats, sections and drops
  golden/                small reference renders (the only images in the repo)
```

## Development

```bash
pytest                                            # run all tests
VINYLVERSE_UPDATE_GOLDEN=1 pytest tests/test_golden.py   # after an intended visual change
```

Audio tests never use real songs: `tests/synth.py` generates drums, bass and chords with exact beat, section and drop times, which serve as the ground truth.

The golden test fails on any visual change. If the change is intended, regenerate the fixture and include the new image in the PR so it gets reviewed.

Contribution rules:

- One logical change per commit; code runs and tests pass after every commit.
- Commit messages start with `feat:`, `fix:`, `refactor:`, `test:`, `docs:` or `chore:`.
- Never commit renders, audio or secrets; `.gitignore` covers them.

## Roadmap

| Milestone | What it adds |
| --- | --- |
| M0 | Glyph renderer and the turntable room still (done) |
| M1 | Audio analysis and a beat-reactive vinyl clip from an MP3 (done) |
| M2 | Template library, scene language and the code panel |
| M3 | LLM director with sandboxed scene scripts |
| M4 | Web app with a job queue |
| M5 | Trending song and segment suggestions |
