"""The director loop: brief, write, check, test, review, and retry with feedback.

Each attempt goes through the same gates: the answer must contain a script,
the script must pass the scene language checks, render in the sandbox, and
pass the review's errors. The first failing gate's problems go back to the
model in the same conversation, so it fixes its draft instead of starting
over. One first try plus three retries by default.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..clock import Clock
from ..lang.check import ScriptError
from ..lang.run import build_spec
from ..lang.spec import SceneSpec
from .brief import SongInfo, make_brief
from .extract import ExtractError, extract
from .llm import LLM, LLMError, Message
from .prompt import first_request, fix_request, system_prompt
from .review import review
from .sandbox import test_render

MAX_ATTEMPTS = 4


@dataclass
class Attempt:
    number: int
    plan: str = ""
    script: str = ""
    stage: str = ""  # the gate that failed: "answer", "language", "render", "review", or "" if it passed
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0
    render_seconds: float = 0.0
    frames: list[dict] = field(default_factory=list)


@dataclass
class Direction:
    model: str
    brief: str
    script: str
    plan: str
    spec: SceneSpec
    attempts: list[Attempt]

    @property
    def warnings(self) -> list[str]:
        return self.attempts[-1].warnings


class DirectorError(RuntimeError):
    def __init__(self, message: str, attempts: list[Attempt], model: str = "", brief: str = ""):
        super().__init__(message)
        self.attempts, self.model, self.brief = attempts, model, brief


def direct(timing: dict, info: SongInfo, llm: LLM, max_attempts: int = MAX_ATTEMPTS, sandbox: bool = True,
           temperature: float = 0.8, log=None) -> Direction:
    clock = Clock.from_dict(timing)
    brief = make_brief(timing, info)
    system = system_prompt()
    messages = [Message("user", first_request(brief))]
    attempts: list[Attempt] = []
    say = log or (lambda msg: None)

    for number in range(1, max_attempts + 1):
        say(f"attempt {number}: asking {llm.name}")
        try:
            reply = llm.complete(system, messages, temperature=temperature)
        except LLMError as exc:
            raise DirectorError(f"the model failed: {exc}", attempts, llm.name, brief) from exc
        attempt = Attempt(number, input_tokens=reply.input_tokens, output_tokens=reply.output_tokens,
                          seconds=reply.seconds)
        attempts.append(attempt)
        messages.append(Message("assistant", reply.text))
        spec = _gates(attempt, reply.text, timing, clock, info, sandbox)
        if spec is not None:
            say(f"attempt {number}: accepted" + (f" ({len(attempt.warnings)} warnings)" if attempt.warnings else ""))
            return Direction(llm.name, brief, attempt.script, attempt.plan, spec, attempts)
        say(f"attempt {number}: {attempt.stage} problems: " + "; ".join(attempt.problems[:3]))
        messages.append(Message("user", fix_request(attempt.problems)))

    raise DirectorError(f"no usable script after {max_attempts} attempts; last problems: "
                        + "; ".join(attempts[-1].problems), attempts, llm.name, brief)


def _gates(attempt: Attempt, text: str, timing: dict, clock: Clock, info: SongInfo,
           sandbox: bool) -> SceneSpec | None:
    """Run one draft through every gate. Returns its spec if it passes, else records why not."""
    try:
        draft = extract(text)
    except ExtractError as exc:
        attempt.stage, attempt.problems = "answer", [str(exc)]
        return None
    attempt.plan, attempt.script = draft.plan, draft.script

    try:
        spec = build_spec(draft.script, clock)
    except ScriptError as exc:
        attempt.stage, attempt.problems = "language", [str(p) for p in exc.problems]
        return None

    check = None
    if sandbox:
        check = test_render(draft.script, timing)
        attempt.render_seconds, attempt.frames = check.seconds, check.frames
        if not check.ok:
            attempt.stage, attempt.problems = "render", check.problems
            return None

    issues = review(spec, clock, check, info.lyrics)
    attempt.warnings = [i.message for i in issues if i.level == "warning"]
    errs = [i.message for i in issues if i.level == "error"]
    if errs:
        attempt.stage, attempt.problems = "review", errs
        return None
    return spec
