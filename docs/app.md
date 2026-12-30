# The web app

The web app puts the whole pipeline behind a browser page: upload a song, watch the job go through its stages, see a preview frame as soon as the scene is chosen, then watch and download the clip.

It has three parts:

- **API** (FastAPI, `vinylverse serve`). Takes uploads, keeps track of jobs and serves the results.
- **Workers** (`vinylverse worker`). Each worker takes one job at a time from the queue and runs analyse → lyrics → scene → render → sound.
- **UI** (Streamlit, `vinylverse ui`). A page that talks to the API, so it can run on another machine.

Jobs are kept in a SQLite database and a folder per job under the data folder (`./data` by default, or `VINYLVERSE_DATA`). The spec planned PostgreSQL. SQLite is enough while the app runs on one machine, and `JobStore` is the only code that touches it, so it can be swapped later.

## Running it

### On your own machine, without Docker

```bash
pip install -e ".[app]"
export VINYLVERSE_MODEL=anthropic:<model id>   # only for the director; examples need no model
export ANTHROPIC_API_KEY=...                   # in your shell, never in a file in the repo

vinylverse serve        # terminal 1: API on http://127.0.0.1:8000 (docs at /docs)
vinylverse ui           # terminal 2: UI on http://127.0.0.1:8501
```

With no Redis set up, `serve` runs jobs on a thread inside the API process (the **local** queue), one at a time. That's fine for trying it out. Jobs that are waiting when you stop the API are marked failed the next time it starts.

To use Redis and separate workers instead:

```bash
export VINYLVERSE_REDIS_URL=redis://localhost:6379/0
vinylverse serve        # now uses the redis queue
vinylverse worker       # run one or more; each takes one job at a time
```

On WSL, run these inside WSL. Open the addresses in a Windows browser as usual: WSL forwards `127.0.0.1` ports.

### With Docker Compose

```bash
cp .env.example .env    # fill in VINYLVERSE_MODEL and the key for its provider
docker compose up --build
docker compose up --build --scale worker=3   # more workers
```

This starts Redis, the API, a worker and the UI with one shared data volume. The UI is on <http://127.0.0.1:8501> and the API on <http://127.0.0.1:8000/docs>. Both are published on this machine only. `.env` is ignored by git and isn't copied into the image.

## Settings

| Variable | Default | What it does |
| --- | --- | --- |
| `VINYLVERSE_DATA` | `./data` | Folder for jobs and the job database |
| `VINYLVERSE_QUEUE` | `redis` if a Redis URL is set, else `local` | Where jobs wait |
| `VINYLVERSE_REDIS_URL` | none | Redis for the queue and workers |
| `VINYLVERSE_MODEL` | none | Director model as `provider:model`, used when a job doesn't name one |
| `VINYLVERSE_API_TOKEN` | none | When set, every API call except `/health` needs `Authorization: Bearer <token>` |
| `VINYLVERSE_API_URL` | `http://127.0.0.1:8000` | Where the UI finds the API |
| `VINYLVERSE_MAX_UPLOAD_MB` | `100` | Largest upload |
| `VINYLVERSE_MAX_WAITING` | `20` | Jobs allowed to wait at once; more get 429 |
| `VINYLVERSE_CHARTS` | `apple:us,deezer:0` | Charts merged into the trending list (see [discovery.md](discovery.md)) |
| `VINYLVERSE_KEEP_DAYS` | `7` | Finished jobs and their files are removed after this; `0` keeps them |

Provider keys (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `OPENAI_BASE_URL`) work as in [director.md](director.md). Workers need them, since workers are what call the model.

## The API

| Call | What it does |
| --- | --- |
| `POST /jobs` | Upload `audio` with form fields `title`, `artist`, `hint`, `scene` (`director` or `example:<name>`), `model`, `lyrics_source`, `start`, `end`, `tempo_scale`, `scale`, `segment` (`auto` or `hook`) and `sound_start` (`0:42`). Returns the queued job (202). |
| `GET /jobs/{id}` | Status (`queued`, `running`, `done`, `failed`), stage, progress from 0 to 1, latest message, error, and the files ready so far |
| `GET /jobs` | Recent jobs, newest first, and how many are waiting |
| `GET /jobs/{id}/files/{name}` | `clip.mp4`, `clip_silent.mp4`, `preview.png`, `scene.py`, `plan.md`, `timing.json` or `director.json`. Add `?download=true` to get a file named after the song. |
| `POST /jobs/{id}/again` | A new job from the same song and segment, skipping the analysis. With no fields it asks the director for a fresh scene. Change `scene`, `model`, `hint`, `title`, `artist` or `scale` to tweak it. |
| `DELETE /jobs/{id}` | Remove a finished job and its files |
| `GET /trending` | Songs trending now on live charts, cached for six hours. `?limit=` sets how many; `?refresh=true` asks the charts again (at most every ten minutes). |
| `GET /options` | The bundled scenes, lyrics sources and the server's default model |
| `GET /health` | Whether the API is up, and which queue it uses |

For example:

```bash
curl -F audio=@song.mp3 -F title="Last Snow" -F scene=example:last_snow -F scale=0.5 http://127.0.0.1:8000/jobs
curl http://127.0.0.1:8000/jobs/<id>
curl -o clip.mp4 http://127.0.0.1:8000/jobs/<id>/files/clip.mp4
```

From Python, `vinylverse.app.client.Client` wraps the same calls.

Uploads must be MP3, WAV, M4A, FLAC or OGG, 15 seconds to 10 minutes long. Options are checked before the file is saved, and the length is checked with ffprobe before the job is queued. A refused upload leaves nothing behind. The API never serves the uploaded song or the lyrics: lyrics only go to the director model.

## Before putting it online

The app is built to run on your own machine. To open it to other people:

1. Set `VINYLVERSE_API_TOKEN` and keep the API behind a reverse proxy with HTTPS. The UI isn't protected by the token, so anyone who can open the UI can make clips; put the UI behind the proxy's own sign-in, or keep it private.
2. Keep an eye on model costs: every director job calls the model up to four times. `VINYLVERSE_MAX_WAITING` limits how many jobs can wait, but not how many a person can make.
3. Uploaded songs are other people's music. Clips keep a silent version so posts can use a platform's licensed audio.
