"""Provider-neutral chat interface.

The director only needs one thing from a model: given a system prompt and a
conversation, return text. Each provider adapts its own API to that.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class Message:
    role: str  # "user" or "assistant"
    content: str


@dataclass
class Reply:
    text: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0


class LLMError(RuntimeError):
    """The provider failed in a way retrying won't fix (bad key, unknown model, bad request)."""


class LLM(Protocol):
    name: str

    def complete(self, system: str, messages: list[Message], max_tokens: int = 4000,
                 temperature: float = 0.8) -> Reply: ...


@dataclass
class FakeLLM:
    """Replays canned replies, for tests and for trying the pipeline offline.

    ``replies`` are returned in order; a callable gets the conversation and
    returns the text, so tests can react to the director's feedback.
    """

    replies: list[str | Callable[[str, list[Message]], str]]
    name: str = "fake:model"
    calls: list[tuple[str, list[Message]]] = field(default_factory=list)

    def complete(self, system: str, messages: list[Message], max_tokens: int = 4000,
                 temperature: float = 0.8) -> Reply:
        self.calls.append((system, list(messages)))
        if len(self.calls) > len(self.replies):
            raise LLMError("fake model has no more replies")
        reply = self.replies[len(self.calls) - 1]
        text = reply(system, messages) if callable(reply) else reply
        return Reply(text, self.name, input_tokens=len(system) // 4, output_tokens=len(text) // 4)


PROVIDERS: dict[str, Callable[..., LLM]] = {}


def provider(name: str):
    """Decorator: register a provider factory under ``name``."""
    def register(factory):
        PROVIDERS[name] = factory
        return factory
    return register


def connect(spec: str, **options) -> LLM:
    """Build a model client from "provider:model", e.g. "anthropic:<model id>"."""
    if ":" not in spec:
        raise LLMError(f"expected provider:model, got '{spec}' (providers: {', '.join(sorted(PROVIDERS))})")
    name, model = spec.split(":", 1)
    if name not in PROVIDERS:
        raise LLMError(f"unknown provider '{name}'; choose from {', '.join(sorted(PROVIDERS))}")
    if not model:
        raise LLMError("the model name is missing after the colon")
    return PROVIDERS[name](model=model, **options)


@provider("fake")
def _fake(model: str, replies=None, **_):
    return FakeLLM(list(replies or []), name=f"fake:{model}")
