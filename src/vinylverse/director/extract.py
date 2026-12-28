"""Pull the plan and the script out of the model's answer.

Models don't always follow the answer form exactly, so this is forgiving:
a ```python block is preferred, any fenced block will do, and as a last
resort the script is taken from the first line that calls template().
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_PLAN = re.compile(r"<plan>\s*(.*?)\s*</plan>", re.S | re.I)
_FENCE = re.compile(r"```[ \t]*(\w*)[^\n]*\n(.*?)```", re.S)


class ExtractError(ValueError):
    pass


@dataclass
class Draft:
    plan: str
    script: str


def extract(reply: str) -> Draft:
    plan_match = _PLAN.search(reply)
    plan = plan_match.group(1).strip() if plan_match else ""

    blocks = [(lang.lower(), body) for lang, body in _FENCE.findall(reply)]
    python = [body for lang, body in blocks if lang in ("python", "py")]
    script = (python or [body for _, body in blocks] or [None])[0]
    if script is None:
        script = _bare_script(reply)
    if not script or "template(" not in script:
        raise ExtractError("the answer had no script: put it in a ```python block that starts with template(...)")
    return Draft(plan, script.strip("\n") + "\n")


def _bare_script(reply: str) -> str | None:
    """No fences: take everything from the title note (or template call) to the end."""
    text = _PLAN.sub("", reply)
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if line.lstrip().startswith("template(")), None)
    if start is None:
        return None
    if start > 0 and lines[start - 1].strip() == "" and start > 1 and lines[start - 2].strip().startswith('"""'):
        start -= 2
    elif start > 0 and lines[start - 1].strip().startswith('"""'):
        start -= 1
    return "\n".join(lines[start:])
