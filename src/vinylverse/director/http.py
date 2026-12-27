"""Small JSON-over-HTTPS helper shared by the providers (standard library only).

Rate limits (429), server errors (5xx) and network hiccups are retried with
exponential backoff, honouring Retry-After. Other errors (bad key, unknown
model, malformed request) fail at once with the provider's own message.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

from .llm import LLMError

RETRIES = 4
BACKOFF = 2.0  # seconds, doubled after each retry
TIMEOUT = 120.0
sleep = time.sleep  # replaced in tests


def post_json(url: str, headers: dict[str, str], body: dict, timeout: float = TIMEOUT,
              retries: int = RETRIES) -> dict:
    data = json.dumps(body).encode("utf-8")
    delay = BACKOFF
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=data, method="POST",
                                     headers={"content-type": "application/json", **headers})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = _detail(exc)
            if exc.code == 429 or exc.code >= 500:
                if attempt == retries:
                    raise LLMError(f"{exc.code} from the provider after {retries + 1} tries: {detail}") from None
                wait = _retry_after(exc)
                if wait is None:  # no hint from the server: back off exponentially
                    wait, delay = delay, delay * 2
                sleep(wait)
                continue
            hint = {401: " (check the API key)", 403: " (the key can't use this model)",
                    404: " (check the model name)"}.get(exc.code, "")
            raise LLMError(f"{exc.code} from the provider{hint}: {detail}") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            if attempt == retries:
                raise LLMError(f"could not reach the provider: {getattr(exc, 'reason', exc)}") from None
            sleep(delay)
            delay *= 2
        except json.JSONDecodeError:
            raise LLMError("the provider sent a reply that isn't JSON") from None
    raise LLMError("unreachable")  # pragma: no cover


def _detail(exc: urllib.error.HTTPError) -> str:
    try:
        payload = json.loads(exc.read().decode("utf-8"))
        err = payload.get("error", payload)
        return (err.get("message") if isinstance(err, dict) else str(err)) or exc.reason
    except Exception:
        return str(exc.reason)


def _retry_after(exc: urllib.error.HTTPError) -> float | None:
    value = exc.headers.get("retry-after") if exc.headers else None
    try:
        return min(60.0, float(value)) if value else None
    except ValueError:
        return None
