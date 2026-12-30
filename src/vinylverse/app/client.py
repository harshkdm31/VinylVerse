"""A small client for the VinylVerse API, used by the web UI (and handy in scripts)."""

from __future__ import annotations

import os

import httpx


class ApiError(RuntimeError):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status


class Client:
    def __init__(self, url: str | None = None, token: str | None = None, http: httpx.Client | None = None):
        url = (url or os.environ.get("VINYLVERSE_API_URL", "http://127.0.0.1:8000")).rstrip("/")
        token = os.environ.get("VINYLVERSE_API_TOKEN", "") if token is None else token
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        self.http = http or httpx.Client(base_url=url, timeout=httpx.Timeout(30, read=300))
        self.http.headers.update(headers)

    def _call(self, method: str, path: str, **kw) -> httpx.Response:
        try:
            r = self.http.request(method, path, **kw)
        except httpx.HTTPError as exc:
            raise ApiError(0, f"can't reach the VinylVerse API: {exc}") from None
        if r.status_code >= 400:
            try:
                detail = r.json().get("detail", r.text)
            except ValueError:
                detail = r.text
            raise ApiError(r.status_code, detail if isinstance(detail, str) else str(detail))
        return r

    def health(self) -> dict:
        return self._call("GET", "/health").json()

    def options(self) -> dict:
        return self._call("GET", "/options").json()

    def trending(self, limit: int = 25) -> dict:
        return self._call("GET", "/trending", params={"limit": limit}).json()

    def create(self, filename: str, data: bytes, **fields) -> dict:
        form = {k: str(v) for k, v in fields.items() if v not in (None, "")}
        return self._call("POST", "/jobs", files={"audio": (filename, data)}, data=form).json()

    def again(self, job_id: str, **fields) -> dict:
        form = {k: str(v) for k, v in fields.items() if v is not None}
        return self._call("POST", f"/jobs/{job_id}/again", data=form).json()

    def job(self, job_id: str) -> dict:
        return self._call("GET", f"/jobs/{job_id}").json()

    def jobs(self, limit: int = 20) -> dict:
        return self._call("GET", "/jobs", params={"limit": limit}).json()

    def file(self, job_id: str, name: str) -> bytes:
        return self._call("GET", f"/jobs/{job_id}/files/{name}").content

    def delete(self, job_id: str) -> None:
        self._call("DELETE", f"/jobs/{job_id}")
