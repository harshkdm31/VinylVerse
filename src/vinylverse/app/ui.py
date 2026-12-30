"""The VinylVerse web UI (Streamlit). It talks to the API, so it can run anywhere.

    vinylverse ui                      # VINYLVERSE_API_URL, default http://127.0.0.1:8000
"""

from __future__ import annotations

import time
from datetime import datetime

import streamlit as st

from vinylverse.app.client import ApiError, Client

REFRESH = 2.0  # seconds between status checks while a job runs
STAGE_NAMES = {"analyse": "Analysing the song", "lyrics": "Finding lyrics", "scene": "Choosing the scene",
               "render": "Rendering", "finish": "Adding the sound", "done": "Done"}


def client() -> Client:
    if "client" not in st.session_state:
        st.session_state.client = Client()
    return st.session_state.client


def open_job(job_id: str | None) -> None:
    st.session_state.job = job_id
    if job_id:
        st.query_params["job"] = job_id
    else:
        st.query_params.clear()


def sidebar(api: Client) -> None:
    with st.sidebar:
        st.header("Clips")
        if st.button("New clip", width="stretch"):
            open_job(None)
            st.rerun()
        try:
            jobs = api.jobs(15)["jobs"]
        except ApiError:
            return
        icons = {"done": "✅", "failed": "⚠️", "running": "⏳", "queued": "🕒"}
        for job in jobs:
            name = job["options"].get("title") or job["options"].get("filename") or job["id"]
            when = datetime.fromtimestamp(job["created"]).strftime("%d %b %H:%M")
            if st.button(f"{icons.get(job['status'], '')} {name[:28]} · {when}", key=f"j{job['id']}",
                         width="stretch"):
                open_job(job["id"])
                st.rerun()


SEGMENTS = {"auto": "Best part of the audio (loudest stretch or drop)",
            "hook": "The chorus, found from the song's synced lyrics"}


def trending_now(api: Client) -> None:
    """Songs trending on live charts; picking one fills in the form. The user still uploads their own copy."""
    with st.expander("Trending now", expanded=False):
        try:
            data = api.trending(20)
        except ApiError as exc:
            st.caption(f"The charts can't be read right now ({exc}).")
            return
        when = datetime.fromtimestamp(data["updated"]).strftime("%d %b %H:%M")
        st.caption(f"From {', '.join(data['charts'])}, updated {when}" + (" (an older list)" if data["stale"] else "")
                   + ". Pick one, then upload a copy you own.")
        for i, song in enumerate(data["songs"]):
            c1, c2 = st.columns([5, 1])
            c1.markdown(f"**{i + 1}. {song['title']}** · {song['artist']}")
            if c2.button("Use", key=f"t{i}", width="stretch"):
                st.session_state.update(form_title=song["title"], form_artist=song["artist"], form_segment="hook")
                st.rerun()


def new_clip(api: Client, choices: dict) -> None:
    st.subheader("Make a clip")
    trending_now(api)
    with st.form("new"):
        song = st.file_uploader("Song", type=["mp3", "wav", "m4a", "flac", "ogg"],
                                help=f"15 s to 10 min, up to {choices['max_upload_mb']} MB")
        c1, c2 = st.columns(2)
        title = c1.text_input("Title", max_chars=120, key="form_title")
        artist = c2.text_input("Artist", max_chars=120, key="form_artist")
        segment = st.radio("Segment", list(SEGMENTS), format_func=SEGMENTS.get, key="form_segment",
                           help="The chorus is what usually trends; it needs the title and artist")
        scenes = ["Director (an LLM writes the scene)"] + [f"Example: {e}" for e in choices["examples"]]
        scene = st.selectbox("Scene", scenes)
        model = st.text_input("Director model", value=choices["default_model"], placeholder="anthropic:model-name",
                              help="provider:model; leave as it is to use the server's default")
        hint = st.text_input("Hint for the director", max_chars=200, placeholder="e.g. a rainy city at night")
        lyrics = st.selectbox("Lyrics", choices["lyrics_sources"], index=choices["lyrics_sources"].index("auto"),
                              help="Only the director reads the lyrics; they never appear in the clip")
        with st.expander("More"):
            c1, c2, c3 = st.columns(3)
            start = c1.number_input("Start (s)", min_value=0.0, value=None, step=1.0)
            end = c2.number_input("End (s)", min_value=0.0, value=None, step=1.0)
            tempo = c3.selectbox("Tempo", ["as detected", "half", "double"])
            sound_start = st.text_input("Trending sound starts at", placeholder="0:42",
                                        help="If you know where the trending sound begins, the clip starts there")
            quick = st.checkbox("Quick preview (half size, renders about 4x faster)")
        go = st.form_submit_button("Make the clip", type="primary")
    if not go:
        return
    if song is None:
        st.error("Choose a song first.")
        return
    fields = dict(title=title, artist=artist, hint=hint, lyrics_source=lyrics, start=start, end=end,
                  segment=segment, sound_start=sound_start.strip(),
                  scene="director" if scene.startswith("Director") else "example:" + scene.split(": ", 1)[1],
                  model=model if scene.startswith("Director") else "",
                  tempo_scale={"as detected": 1, "half": 0.5, "double": 2}[tempo], scale=0.5 if quick else 1.0)
    try:
        job = api.create(song.name, song.getvalue(), **fields)
    except ApiError as exc:
        st.error(str(exc))
        return
    open_job(job["id"])
    st.rerun()


def show_job(api: Client, job_id: str) -> None:
    try:
        job = api.job(job_id)
    except ApiError as exc:
        st.error(str(exc))
        if exc.status == 404:
            open_job(None)
        return
    opts = job["options"]
    name = " — ".join(filter(None, (opts.get("title"), opts.get("artist")))) or opts.get("filename", job_id)
    st.subheader(name)
    if job["parent"]:
        st.caption(f"made again from {job['parent']}")

    if job["status"] in ("queued", "running"):
        label = "Waiting for a worker" if job["status"] == "queued" else STAGE_NAMES.get(job["stage"], job["stage"])
        st.progress(job["progress"], text=f"{label}: {job['message']}" if job["message"] else label)
    elif job["status"] == "failed":
        st.error(f"This clip failed at \"{STAGE_NAMES.get(job['stage'], 'the start')}\": {job['error']}")

    files = job["files"]
    if job["status"] == "done" and "clip.mp4" in files:
        clip = api.file(job_id, "clip.mp4")
        left, right = st.columns([3, 2])
        left.video(clip)
        with right:
            st.download_button("Download the clip", clip, file_name=f"vinylverse-{job_id}.mp4", mime="video/mp4",
                               type="primary", width="stretch")
            if "scene.py" in files:
                st.download_button("Download the scene script", api.file(job_id, "scene.py"),
                                   file_name=f"vinylverse-{job_id}-scene.py", width="stretch")
            again(api, job)
    elif "preview.png" in files:
        st.image(api.file(job_id, "preview.png"), caption="Preview at the drop", width=360)

    if "scene.py" in files:
        with st.expander("Scene script"):
            st.code(api.file(job_id, "scene.py").decode(), language="python")
    if "plan.md" in files:
        with st.expander("Director's plan"):
            st.markdown(api.file(job_id, "plan.md").decode())
    if job["status"] == "failed":
        again(api, job)

    if job["status"] in ("queued", "running"):
        time.sleep(REFRESH)
        st.rerun()


def again(api: Client, job: dict) -> None:
    st.markdown("**Try again**")
    hint = st.text_input("New hint (optional)", value=job["options"].get("hint", ""), key="again_hint")
    c1, c2 = st.columns(2)
    fresh = c1.button("New scene", width="stretch", help="Same song and segment, a fresh scene")
    full = c2.button("Full size", width="stretch", disabled=job["options"].get("scale", 1) >= 1,
                     help="Render this again at 1080x1920")
    if not (fresh or full):
        return
    try:
        child = api.again(job["id"], hint=hint, scale=1.0 if full else None)
    except ApiError as exc:
        st.error(str(exc))
        return
    open_job(child["id"])
    st.rerun()


def main() -> None:
    st.set_page_config(page_title="VinylVerse", page_icon="💿", layout="wide")
    st.title("VinylVerse")
    st.caption("A song in, a beat-synced ASCII-art vinyl clip out.")
    api = client()
    try:
        choices = api.options()
    except ApiError as exc:
        st.error(f"{exc}. Start it with `vinylverse serve`, or set VINYLVERSE_API_URL.")
        return
    if "job" not in st.session_state:
        st.session_state.job = st.query_params.get("job")
    sidebar(api)
    if st.session_state.job:
        show_job(api, st.session_state.job)
    else:
        new_clip(api, choices)


main()
