"""OpenAI Chat Completions provider: "openai:<model id>".

Needs OPENAI_API_KEY. OPENAI_BASE_URL points it at any OpenAI-compatible
server instead (other hosted models, or a local one), which is how most
other providers can take part in the bake-off. A local server that needs
no key can use OPENAI_API_KEY=none.
"""

from __future__ import annotations

import os
import time

from .http import post_json
from .llm import LLMError, Message, Reply, provider


class OpenAI:
    def __init__(self, model: str, api_key: str | None = None, base_url: str | None = None):
        self.model = model
        self.name = f"openai:{model}"
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY", "")
        self.base_url = (base_url or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        if not self.api_key:
            raise LLMError("set OPENAI_API_KEY to use an OpenAI model (or OPENAI_API_KEY=none for a local server)")

    def complete(self, system: str, messages: list[Message], max_tokens: int = 4000,
                 temperature: float = 0.8) -> Reply:
        start = time.perf_counter()
        headers = {} if self.api_key == "none" else {"authorization": f"Bearer {self.api_key}"}
        official = self.base_url.startswith("https://api.openai.com")
        body = {"model": self.model, "temperature": temperature,
                "messages": [{"role": "system", "content": system}]
                + [{"role": m.role, "content": m.content} for m in messages]}
        # OpenAI's own API wants max_completion_tokens; most compatible servers want max_tokens.
        body["max_completion_tokens" if official else "max_tokens"] = max_tokens
        try:
            data = post_json(f"{self.base_url}/chat/completions", headers, body)
        except LLMError as exc:
            # Some models only allow their default temperature: try once more without it.
            if "400" not in str(exc) or "temperature" not in str(exc).lower():
                raise
            body.pop("temperature")
            data = post_json(f"{self.base_url}/chat/completions", headers, body)
        try:
            text = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError):
            raise LLMError("the provider's reply had no message") from None
        if not text:
            raise LLMError("the model returned no text")
        usage = data.get("usage") or {}
        return Reply(text, self.name, usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0),
                     time.perf_counter() - start)


@provider("openai")
def _openai(model: str, **options):
    return OpenAI(model, **options)
