# The director

The director is an LLM that reads the song and writes the scene script. Any chat model can do it; you choose one with `provider:model`.

## Setup

| Provider | `--model` | Needs |
| --- | --- | --- |
| Anthropic | `anthropic:<model id>` | `ANTHROPIC_API_KEY` |
| OpenAI | `openai:<model id>` | `OPENAI_API_KEY` |
| Any OpenAI-compatible server (other hosts, or a local model) | `openai:<model id>` | `OPENAI_BASE_URL`, and `OPENAI_API_KEY` (`none` if the server needs no key) |

Use the model ids from your provider's documentation. To avoid typing `--model` every time, set `VINYLVERSE_MODEL`:

```bash
export ANTHROPIC_API_KEY=...            # or OPENAI_API_KEY=...
export VINYLVERSE_MODEL=anthropic:<model id>
```

Keep keys in your shell profile or a `.env` file you load yourself. `.env` is in `.gitignore`; never commit a key.

## Use

```bash
vinylverse clip song.mp3 -o out/song --director --title "Song" --artist "Artist" --lyrics lyrics.txt --hint "cozy"
```

or, step by step:

```bash
vinylverse analyze song.mp3 -o out/song
vinylverse direct out/song --title "Song" --lyrics lyrics.txt
vinylverse check out/song/scene.py --timing out/song/timing.json   # optional: see what it wrote
vinylverse clip song.mp3 -o out/song --reuse --script out/song/scene.py
```

Everything except `--model` is optional, but the title and lyrics help the director find an image for the scene. A `--hint` steers the mood ("neon", "winter evening", "tender").

## What happens

1. **Brief.** The song is described in words: clip length, tempo and its feel, the drop and its bar, each section with its energy, a loudness-per-bar sparkline, and your title, artist, hint and lyrics (trimmed to 1,500 characters).
2. **Prompt.** The model gets its role, craft rules (one idea; the drop is the big moment; tie every change to the music; which template fits which mood; short notes; never quote lyrics), the full [scene language reference](scene-language.md) and two worked examples.
3. **Answer.** It replies with a short plan and a script.
4. **Gates.** The script must pass four gates in order:
   - **answer**: there is a script in the reply;
   - **language**: it passes the scene language checks;
   - **render**: six quarter-size test frames render in a separate process, with a 60 s time limit, a 2 GB memory cap and an 8 MB file-size cap;
   - **review**: the record turns, ripples show the beat, something happens at the drop, the frames move, and no note quotes six or more words of the lyrics.
5. **Retry.** The first gate's problems go back to the model in the same conversation, and it fixes its draft. One try plus three retries by default (`--attempts`).

The script never runs as Python: it is parsed and walked by VinylVerse's own interpreter, so it can only do what the building blocks allow.

## What it writes

| File | Contents |
| --- | --- |
| `scene.py` | The accepted script |
| `plan.md` | The director's plan and the brief it worked from |
| `director.json` | Model, attempts, token totals, timings, warnings, and each attempt's failing gate and problems |
| `scene_rejected.py` | Only on failure: the last draft, to see what went wrong |

Running the same song with the same model and options again reuses `scene.py` instead of calling the model; `--redirect` asks for a new one.

## Privacy and cost

The brief, including any lyrics you pass, is sent to the provider you choose. Nothing is sent without `--director` or `direct`. Each attempt is one model call with a system prompt of about 9,000 characters plus the brief; `director.json` records the tokens used.

## When it fails

`vinylverse direct` and `clip --director` print each attempt's problems as they happen. If every attempt fails, read `director.json` and `scene_rejected.py`, try again (a new attempt often works), try `--hint`, or render a bundled scene with `--example`.
