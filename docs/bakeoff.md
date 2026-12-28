# The bake-off

The bake-off picks the director model and the lyrics source by testing them on your own songs, instead of guessing. It answers two questions:

1. **Which model writes the best scenes?** It must produce a usable scene for every song (the M3 check: no manual fixes), and the winner is the one whose clips you rate highest without knowing which model made them.
2. **Which lyrics source is most accurate?** It is scored against lyrics you have checked by hand.

## 1. Pick 10 songs

Spread them out: slow and fast, a clear drop and no drop, acoustic and dense, at least one not in English, one instrumental, and one over 150 BPM. Keep the files in the repo's `audio/` folder, which Git ignores, so they never get committed.

For a few songs (three or more), make a **reference lyrics file** you have checked yourself: an `.lrc` file with times (best) or plain text. Many players and LRCLIB export LRC; correct it by ear.

Copy `docs/bakeoff-songs.example.json` to `audio/manifest.json` and fill it in. Paths are relative to the manifest:

```json
{"id": "song01", "audio": "song01.mp3", "title": "Title", "artist": "Artist", "lyrics_reference": "song01.lrc"}
```

Add `"tempo_scale": 2` for a fast song tracked at half tempo, and `"start"`/`"end"` to pin a segment.

## 2. Run it

```bash
pip install -e ".[lyrics]"                 # adds faster-whisper for the whisper source
export ANTHROPIC_API_KEY=...  OPENAI_API_KEY=...
vinylverse bakeoff run audio/manifest.json -o bakeoff \
    --models anthropic:<model id>,openai:<model id> \
    --lyrics-sources lrclib,whisper:small
```

Any OpenAI-compatible model can join through `OPENAI_BASE_URL` (see [director.md](director.md)). For each song, the run:

- analyses it once;
- tries every lyrics source and scores it against your reference;
- has every model direct it, giving them all the same lyrics (your reference if there is one, otherwise the first source that found some);
- renders a small preview with sound of each accepted scene.

Progress prints as it goes, and results are appended to `bakeoff/models.jsonl` and `bakeoff/lyrics.jsonl`. If the run stops, run the same command again and it picks up where it left off. `--fresh` starts over (the song analyses are kept), and `--no-previews` skips the clips.

Cost: about one to four model calls per song per model; `models.jsonl` records the tokens.

## 3. Rate the clips blind

```bash
vinylverse bakeoff blind -o bakeoff
```

This copies every preview into `bakeoff/blind/` as `song01_A.mp4`, `song01_B.mp4` and so on, shuffled per song, and writes `bakeoff/blind/ratings.csv`. Watch each clip with sound and give it 1–5 for:

| Column | Question |
| --- | --- |
| `fits_song` | Does the scene feel like this song? |
| `looks_good` | Is it nice to watch? |
| `in_sync` | Do the big moments land on the music? |

Leave a cell empty if you can't judge it. **Don't open `key.json`** (which clip is which model) until you're done.

## 4. See the result

```bash
vinylverse bakeoff score -o bakeoff
```

This prints and saves `bakeoff/summary.md` (and `summary.json`):

- **Models**: share of songs with a usable scene, first-try rate, attempts, tokens, time, and the three ratings.
- **Lyrics sources**: how often each found lyrics and synced them, word error rate (0 is perfect; 0.3 is about 3 words in 10 wrong) and the share of lines within half a second.
- **Recommendation**: the best-rated model among those that handled every song, and the most accurate lyrics source among those that found lyrics for at least 80% of songs.

Then set the winner as your default (`VINYLVERSE_MODEL`) and use the winning lyrics source with `--lyrics-source`.

## Lyrics sources

| Source | How | Good at | Weak at |
| --- | --- | --- | --- |
| `lrclib` | Looks the song up on [LRCLIB](https://lrclib.net), a free open lyrics database | Exact words with times, instantly | Songs it doesn't know; needs title and artist |
| `whisper[:size]` | Transcribes the clip's audio on your CPU with faster-whisper (`tiny`, `base`, `small`, `medium`, ...) | Any song | Mishears words in dense mixes; slower; bigger sizes are slower but better |
| `file:PATH` | Your own LRC or text file | Whatever you give it | — |
| `auto` | LRCLIB if title and artist are known, else Whisper | — | — |

Lyrics are only ever sent to the director model, for meaning and imagery. They are never drawn into a clip, and the review refuses scripts that quote them.
