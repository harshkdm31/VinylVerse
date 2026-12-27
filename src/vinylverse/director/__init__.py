"""The director: an LLM reads the song and writes the scene script.

Any chat model can direct. Providers are selected by a "provider:model"
string, so the M3 bake-off can compare them on equal terms.
"""

# Providers register themselves on import.
from . import anthropic, openai  # noqa: E402,F401

from .llm import connect  # noqa: E402,F401
