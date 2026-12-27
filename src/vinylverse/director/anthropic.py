"""Anthropic Messages API provider: "anthropic:<model id>".

Needs ANTHROPIC_API_KEY. ANTHROPIC_BASE_URL can point elsewhere (a proxy,
or a test server).
"""

from __future__ import annotations

import os
import time

from .http import post_json
from .llm import LLMError, Message, Reply, provider

API_VERSION = "2023-06-01"


class Anthropic:
    def __init__(self, model: str, api_key: str | None = None, base_url: str | None = None):
        self.model = model
        self.name = f"anthropic:{model}"
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        self.base_url = (base_url or os.environ.get("ANTHROPIC_BASE_URL") or "https://api.anthropic.com").rstrip("/")
        if not self.api_key:
            raise LLMError("set ANTHROPIC_API_KEY to use an Anthropic model")

    def complete(self, system: str, messages: list[Message], max_tokens: int = 4000,
                 temperature: float = 0.8) -> Reply:
        start = time.perf_counter()
        data = post_json(
            f"{self.base_url}/v1/messages",
            {"x-api-key": self.api_key, "anthropic-version": API_VERSION},
            {"model": self.model, "max_tokens": max_tokens, "temperature": temperature, "system": system,
             "messages": [{"role": m.role, "content": m.content} for m in messages]},
        )
        text = "".join(block.get("text", "") for block in data.get("content", []) if block.get("type") == "text")
        if not text:
            raise LLMError("the model returned no text")
        usage = data.get("usage", {})
        return Reply(text, self.name, usage.get("input_tokens", 0), usage.get("output_tokens", 0),
                     time.perf_counter() - start)


@provider("anthropic")
def _anthropic(model: str, **options):
    return Anthropic(model, **options)
