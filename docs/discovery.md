# Song discovery

Discovery answers two questions: which songs are worth making a clip of right now, and which part of a song to use.

## Trending songs

```bash
vinylverse trending                       # top 20 from apple:us and deezer:0
vinylverse trending --charts apple:in -n 50
vinylverse trending --json --refresh
```

The list merges live charts that need no key or account:

| Chart | What it is |
| --- | --- |
| `apple:<country>` | Apple Music's most-played songs in a country, from its public RSS feed (`apple:us`, `apple:in`, `apple:gb` ...) |
| `deezer:<id>` | Deezer's top tracks from its public API (`deezer:0` is the main chart) |

Each chart position counts toward a song's score, most at the top, and songs on more than one chart get a bonus. Titles are compared without "feat." credits and remaster or radio-edit tags, so the same song from two charts becomes one entry.

The list is kept for six hours: in `VINYLVERSE_DATA` (the app's data folder) or `~/.cache/vinylverse` for the command line. If one chart can't be read, the rest still count and the list says which chart failed. If every chart fails, the last good list for the same charts is used and marked as old. Set `VINYLVERSE_CHARTS` (for example `apple:in,deezer:0`) to choose the charts for both the command and the app.

Only song names, positions, links and artwork are read. The charts also list audio previews; those are never used. Audio stays upload only, so a trending song still needs a copy you own.

TikTok's own popular-tracks data would be the most direct source, but it needs an approved developer account. Charts are the fallback the spec planned for, and a new source only needs a function that returns `ChartSong`s, added to `discover/charts.py`.

## Trend-based segments

The part of a song that trends on short-video apps is nearly always the hook. Two options steer the segment toward it:

```bash
vinylverse clip song.mp3 --segment hook --title "Last Snow" --artist "Ada"   # the chorus, from the synced lyrics
vinylverse clip song.mp3 --sound-start 0:42                                  # where a trending sound starts
```

`analyze` takes the same options. In the app, they are the **Segment** choice and **Trending sound starts at** under More. In the API, they are the `segment=hook` and `sound_start=0:42` form fields.

**How `--segment hook` works.**

1. **Look up the lyrics.** It fetches the song's timed lyrics from LRCLIB. The request includes the upload's length, so the lyrics match this recording and not a radio edit or a live version. If even the last line comes after the upload ends, the lyrics are treated as a different version and not used.
2. **Find the hook.** The hook is the line that comes back most often. Lines count as the same when they differ only in case, punctuation, filler like "oh" or "yeah", repeated words, or a little wording.
3. **Find where each chorus starts.** Each repeat of the hook is traced back to the start of its chorus. A line counts as part of the chorus only if it also comes back just before the hook in another chorus, so a repeated verse line doesn't pull the start too early.
4. **Choose the segment.** A window that opens on the bar line at or just before a chorus start gets more weight than a drop. Among the choruses, the loudest one wins.

If the song has no timed lyrics, nothing repeats, the timing doesn't fit, or LRCLIB can't be reached, the segment is picked from the audio as before, and the output says why.

The lyrics only give times here. Their words never appear in the clip, the segment's reason, the job's messages or the API, in line with the spec's rule on lyric text.

**How `--sound-start` works.** The segment opens on the bar line at or just before that moment, at the usual length. It is pulled back if the song ends too soon for a full window. An explicit `--start` and `--end` still take priority over both options.
