# VinylVerse

Upload a song, get a reel: an AI choreographs its chorus or drop into a beat-synced ASCII-art scene playing on a spinning vinyl.

> **Status:** all six milestones are built: the renderer, audio analysis, scene language, LLM director with its bake-off, the web app, and song discovery (trending songs and trend-based segments).

## How it works

1. The song's best 15–30 seconds are picked (chorus or drop).
2. Audio analysis writes a timing sheet: tempo, beats, drop, sections, energy.
3. An LLM reads the lyrics, mood and timing and plans the scene.
4. The plan becomes a short scene script built from hand-made building blocks.
5. Every frame is drawn as text characters and encoded to MP4.

All five steps exist. You can also skip step 3 and pick or write the scene script yourself.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pip install -e ".[lyrics]"   # optional: Whisper transcription for lyrics
pip install -e ".[app]"      # optional: the web app
```

Requires Python 3.10+, ffmpeg on your PATH, and the Cairo library (`libcairo2` on Debian/Ubuntu, `cairo` on Homebrew). Glyphs use the DejaVu Sans Mono font, which most Linux systems ship; install it if your system lacks it.

## Usage

Run the web app and use it in your browser (see [docs/app.md](docs/app.md), which also covers Docker Compose):

```bash
vinylverse serve      # API on http://127.0.0.1:8000
vinylverse ui         # UI on http://127.0.0.1:8501
```

Or use the command line. Turn a song into a clip, with an LLM writing the scene (see [docs/director.md](docs/director.md) for setup):

```bash
export ANTHROPIC_API_KEY=...     # or OPENAI_API_KEY=...
vinylverse clip song.mp3 -o out/ --director --model anthropic:<model id> --title "Song" --lyrics lyrics.txt
```

Or without an LLM:

```bash
vinylverse clip song.mp3 -o out/                        # out/clip.mp4, out/clip_silent.mp4, timing.json, segment.wav
vinylverse clip song.mp3 -o out/ --example last_snow    # pick a bundled scene
vinylverse clip song.mp3 -o out/ --script my_scene.py   # or write your own
vinylverse clip song.mp3 -o out/ --scale 0.5            # half-size preview, about 4x faster
vinylverse clip song.mp3 -o out/ --reuse                # re-render without re-analysing
```

Work with scene scripts:

```bash
vinylverse examples                                     # list the bundled scenes
vinylverse check my_scene.py                            # check a script and see what each line does
vinylverse check my_scene.py --timing out/timing.json   # ...with this song's real times
vinylverse direct out/ --model openai:<model id>        # have an LLM write out/scene.py for an analysed song
vinylverse lyrics out/ --source auto --title T --artist A  # find lyrics for the director (LRCLIB or Whisper)
```

Find songs worth a clip, and start the clip on the part that trends (see [docs/discovery.md](docs/discovery.md)):

```bash
vinylverse trending                                     # songs trending now on live charts
vinylverse clip song.mp3 -o out/ --segment hook --title "Song" --artist "Artist"   # open on the chorus
vinylverse clip song.mp3 -o out/ --sound-start 0:42     # open where a trending sound starts
```

Choose the director model and lyrics source by testing them on your own songs: see [docs/bakeoff.md](docs/bakeoff.md).

```bash
vinylverse bakeoff run audio/manifest.json --models anthropic:<id>,openai:<id> --lyrics-sources lrclib,whisper:small
vinylverse bakeoff blind     # anonymous previews to rate 1-5
vinylverse bakeoff score     # summary.md with the recommendation
```

The bottom third of every frame is the code panel: the scene script types itself in, each line lighting up when its moment comes, with the tempo, bar and beat in the status bar. `clip.mp4` has the segment's audio; `clip_silent.mp4` is the same video without it, for adding the song from a platform's licensed library when posting.

A full-size frame takes about 50 ms on 2 CPU cores, so a 23 s clip (697 frames at 30 fps) renders in about 35 s, plus a few seconds of analysis.

## Scenes

| Example | Template | What happens |
| --- | --- | --- |
| `classic` | `turntable_room` | The record turns and ripples on every beat; the room flashes on the drop |
| `last_snow` | `snow_diorama` | Snow settles on the record among small trees, a lamp post lights, a figure appears on the drop, then it melts |
| `let_it_ripple` | `liquid_groove` | A chrome ball drops onto the record on the drop, the vinyl ripples like liquid, a glowing streak runs down the groove |
| `bloom` | `bloom` | A rose grows from the spindle and opens on the drop, then drops a petal every beat |

A scene script is a short list of calls:

```python
"""Last snow on the record."""

template("snow_diorama")
spin()
snow_cover(start=0, full=drop - beats(2))
lamp_post(on=drop - beats(1))
figure(appear=drop, pose="lying")
melt(start=end - bars(2))
```

It looks like Python but never runs as Python: it is parsed, checked against a whitelist, and walked by VinylVerse's own interpreter, so a script can only do what its building blocks allow. The full list of blocks, times and rules is in [docs/scene-language.md](docs/scene-language.md), generated from the code.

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

## Writing a new building block

Blocks are listed in `lang/catalog.py` (name, parameters, ranges, docs) and drawn by a function registered with `@set_piece("name", "record" | "room")` in `scenes/`. A record piece gets a `RecordView` with coordinates that turn with the record; a room piece draws over the whole room. After adding one, regenerate the docs with `python -m vinylverse.lang.reference > docs/scene-language.md`; a test fails until you do.

Inside a drawing function, time comes from the `Clock`, which answers musical questions about time `t`, so nothing hard-codes timestamps:

```python
clock.pulse(t)          # 1.0 on a beat, decaying after it
clock.beat_phase(t)     # 0..1 through the current beat
clock.energy_at(t)      # loudness 0..1; clock.band_at("low", t) for the bass
clock.since_drop(t)     # seconds since the drop, or None before it
clock.section_at(t)     # the current section: label, start, end, energy
```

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
  scenes/turntable_room.py  the base set piece: room, desk, turntable, with layer hooks
  scenes/scripted.py     renders a SceneSpec: core blocks and the set-piece registry
  scenes/snow.py, liquid.py, bloom.py  the three set pieces
  scenes/palettes.py     night, winter, dusk, neon
  lang/                  scene language: catalog, checker, interpreter, generated reference
  examples/              bundled scene scripts
  panel.py               the code panel under the scene
  director/              the LLM director: providers, brief, prompt, sandbox, review, retry loop, cache
  lyrics/                lyric lines and LRC, LRCLIB, Whisper, the lyrics stage
  bakeoff/               test-set manifest, runner, lyrics scoring, blind rating, scoreboard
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
- Commit messages start with `feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `build:` or `chore:`.
- Never commit renders, audio or secrets; `.gitignore` covers them.

## Roadmap

| Milestone | What it adds |
| --- | --- |
| M0 | Glyph renderer and the turntable room still (done) |
| M1 | Audio analysis and a beat-reactive vinyl clip from an MP3 (done) |
| M2 | Template library, scene language and the code panel (done) |
| M3 | LLM director with sandboxed scene scripts, and the model and lyrics bake-off (done; run it on your songs) |
| M4 | Web app with a job queue (done) |
| M5 | Trending song and segment suggestions (done) |
